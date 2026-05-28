"""
Service Registry Implementation
A simple Eureka-like service registry for service discovery
This simulates Spring Cloud Eureka functionality in Python
Uses file-based storage for shared access across processes
"""

import json
import threading
import time
import os
from datetime import datetime
from typing import Dict, List, Optional

REGISTRY_FILE = 'service_registry.json'

class ServiceRegistry:
    """
    Centralized service registry for service discovery.
    Services register themselves here, and clients can discover services dynamically.
    Similar to Spring Cloud Eureka.
    Uses file-based storage for inter-process communication.
    """

    def __init__(self):
        self.lock = threading.RLock()
        self.heartbeat_timeout = 30  # seconds
        self._ensure_registry_file()

    def _ensure_registry_file(self):
        """Ensure registry file exists"""
        if not os.path.exists(REGISTRY_FILE):
            with open(REGISTRY_FILE, 'w') as f:
                json.dump({'services': {}}, f)

    def _load_services(self) -> Dict[str, List[Dict]]:
        """Load services from file"""
        try:
            with open(REGISTRY_FILE, 'r') as f:
                data = json.load(f)
                return data.get('services', {})
        except:
            return {}

    def _save_services(self, services: Dict[str, List[Dict]]):
        """Save services to file"""
        try:
            with open(REGISTRY_FILE, 'w') as f:
                json.dump({'services': services}, f, indent=2)
        except Exception as e:
            print(f"[ERROR] Failed to save registry: {e}")

    @property
    def services(self) -> Dict[str, List[Dict]]:
        """Get services from file"""
        return self._load_services()

    def register(self, service_name: str, instance_id: str, host: str, port: int,
                metadata: Dict = None) -> bool:
        """
        Register a service instance with the registry

        Args:
            service_name: Name of the service (e.g., "student-service")
            instance_id: Unique identifier for this instance
            host: Host/IP address of the service
            port: Port the service is running on
            metadata: Additional metadata about the service

        Returns:
            True if registration successful
        """
        with self.lock:
            services = self._load_services()

            if service_name not in services:
                services[service_name] = []

            instance = {
                'instanceId': instance_id,
                'host': host,
                'port': port,
                'url': f"http://{host}:{port}",
                'status': 'UP',
                'registeredAt': datetime.now().isoformat(),
                'lastHeartbeat': datetime.now().isoformat(),
                'metadata': metadata or {},
                'healthCheckUrl': f"http://{host}:{port}/health"
            }

            # Remove if already exists
            services[service_name] = [
                s for s in services[service_name]
                if s['instanceId'] != instance_id
            ]

            services[service_name].append(instance)
            self._save_services(services)
            print(f"[REGISTRY] Service registered: {service_name}:{instance_id} at {host}:{port}")
            return True

    def deregister(self, service_name: str, instance_id: str) -> bool:
        """
        Deregister a service instance from the registry

        Args:
            service_name: Name of the service
            instance_id: Instance identifier

        Returns:
            True if deregistration successful
        """
        with self.lock:
            services = self._load_services()
            if service_name in services:
                services[service_name] = [
                    s for s in services[service_name]
                    if s['instanceId'] != instance_id
                ]
                if not services[service_name]:
                    del services[service_name]
                self._save_services(services)
                print(f"[REGISTRY] Service deregistered: {service_name}:{instance_id}")
                return True
        return False

    def heartbeat(self, service_name: str, instance_id: str) -> bool:
        """
        Register a heartbeat from a service instance
        Used to detect if a service is still alive

        Args:
            service_name: Name of the service
            instance_id: Instance identifier

        Returns:
            True if heartbeat recorded successfully
        """
        with self.lock:
            services = self._load_services()
            if service_name in services:
                for instance in services[service_name]:
                    if instance['instanceId'] == instance_id:
                        instance['lastHeartbeat'] = datetime.now().isoformat()
                        self._save_services(services)
                        return True
        return False

    def get_service_url(self, service_name: str) -> Optional[str]:
        """
        Get the URL of a service (load-balanced)

        Args:
            service_name: Name of the service

        Returns:
            URL of the service or None if not found
        """
        services = self._load_services()
        if service_name in services and services[service_name]:
            # Simple round-robin (just return first available)
            instance = services[service_name][0]
            return instance['url']
        return None

    def get_all_instances(self, service_name: str) -> List[Dict]:
        """
        Get all instances of a service

        Args:
            service_name: Name of the service

        Returns:
            List of service instances
        """
        services = self._load_services()
        return services.get(service_name, [])

    def list_all_services(self) -> Dict[str, List[Dict]]:
        """
        Get all services and their instances

        Returns:
            Dictionary of services
        """
        return self._load_services()

    def get_service_count(self) -> int:
        """Get count of registered services"""
        return len(self._load_services())


class RegistryClient:
    """
    Client for service instances to interact with the registry
    Handles registration, heartbeat, and deregistration
    """

    def __init__(self, service_name: str, instance_id: str, host: str, port: int):
        """
        Initialize registry client

        Args:
            service_name: Name of this service
            instance_id: Unique identifier for this instance
            host: Host this service is running on
            port: Port this service is running on
        """
        self.service_name = service_name
        self.instance_id = instance_id
        self.host = host
        self.port = port
        self.registry = registry
        self.heartbeat_thread = None
        self.running = False

    def register(self, metadata: Dict = None) -> bool:
        """
        Register this service instance with the registry
        Starts heartbeat thread

        Args:
            metadata: Optional metadata about this service

        Returns:
            True if registration successful
        """
        success = self.registry.register(
            self.service_name,
            self.instance_id,
            self.host,
            self.port,
            metadata
        )

        if success:
            self.running = True
            self.heartbeat_thread = threading.Thread(target=self._send_heartbeats, daemon=True)
            self.heartbeat_thread.start()

        return success

    def deregister(self) -> bool:
        """
        Deregister this service instance from the registry
        Stops heartbeat thread

        Returns:
            True if deregistration successful
        """
        self.running = False
        return self.registry.deregister(self.service_name, self.instance_id)

    def _send_heartbeats(self):
        """Send periodic heartbeats to the registry"""
        while self.running:
            try:
                self.registry.heartbeat(self.service_name, self.instance_id)
                time.sleep(10)  # Heartbeat every 10 seconds
            except Exception as e:
                print(f"[HEARTBEAT ERROR] {e}")
                time.sleep(5)


# Global registry instance - shared across all processes via file
registry = ServiceRegistry()


__all__ = ['ServiceRegistry', 'RegistryClient', 'registry']