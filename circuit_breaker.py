"""
Circuit Breaker Pattern Implementation
Provides fault tolerance and resilience for inter-service communication
Similar to Spring Cloud Hystrix/Resilience4j
"""

import time
import threading
from enum import Enum
from typing import Callable, Any, Optional, Dict
from functools import wraps
from datetime import datetime, timedelta
import requests


class CircuitState(Enum):
    """States of the circuit breaker"""
    CLOSED = "CLOSED"  # Normal operation
    OPEN = "OPEN"  # Failing, reject calls
    HALF_OPEN = "HALF_OPEN"  # Testing if service recovered


class CircuitBreaker:
    """
    Circuit Breaker for managing failures in inter-service calls.

    States:
    - CLOSED: Normal state, requests pass through
    - OPEN: Requests are blocked, fail fast
    - HALF_OPEN: Testing if service recovered, allowing limited requests
    """

    def __init__(self,
                 name: str,
                 failure_threshold: int = 5,
                 recovery_timeout: int = 30,
                 success_threshold: int = 2):
        """
        Initialize Circuit Breaker

        Args:
            name: Name of the circuit breaker (for logging)
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds before attempting recovery (HALF_OPEN)
            success_threshold: Number of successes needed to close circuit from HALF_OPEN
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.last_state_change = datetime.now()

        self.lock = threading.RLock()

        # Statistics
        self.total_calls = 0
        self.total_failures = 0
        self.total_successes = 0
        self.total_rejections = 0

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Execute a function with circuit breaker protection

        Args:
            func: Function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments

        Returns:
            Function result or fallback response

        Raises:
            CircuitBreakerOpenException: If circuit is OPEN
        """
        with self.lock:
            self._check_state()

            if self.state == CircuitState.OPEN:
                self.total_rejections += 1
                raise CircuitBreakerOpenException(
                    f"Circuit breaker '{self.name}' is OPEN. Service unavailable."
                )

            self.total_calls += 1

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise e

    def _on_success(self):
        """Handle successful call"""
        with self.lock:
            self.total_successes += 1

            if self.state == CircuitState.HALF_OPEN:
                self.success_count += 1
                if self.success_count >= self.success_threshold:
                    self._close()
            elif self.state == CircuitState.CLOSED:
                self.failure_count = 0

    def _on_failure(self):
        """Handle failed call"""
        with self.lock:
            self.total_failures += 1
            self.failure_count += 1
            self.last_failure_time = datetime.now()

            if self.state == CircuitState.HALF_OPEN:
                # Failure while testing recovery, reopen circuit
                self._open()
            elif self.state == CircuitState.CLOSED and self.failure_count >= self.failure_threshold:
                self._open()

    def _check_state(self):
        """Check if state should transition"""
        if self.state == CircuitState.OPEN:
            time_since_failure = datetime.now() - self.last_failure_time
            if time_since_failure.total_seconds() >= self.recovery_timeout:
                self._half_open()

    def _open(self):
        """Transition to OPEN state"""
        old_state = self.state
        self.state = CircuitState.OPEN
        self.last_state_change = datetime.now()
        print(f"[CIRCUIT BREAKER '{self.name}'] {old_state.value} -> {self.state.value}")

    def _half_open(self):
        """Transition to HALF_OPEN state"""
        old_state = self.state
        self.state = CircuitState.HALF_OPEN
        self.success_count = 0
        self.failure_count = 0
        self.last_state_change = datetime.now()
        print(f"[CIRCUIT BREAKER '{self.name}'] {old_state.value} -> {self.state.value} (testing recovery)")

    def _close(self):
        """Transition to CLOSED state"""
        old_state = self.state
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_state_change = datetime.now()
        print(f"[CIRCUIT BREAKER '{self.name}'] {old_state.value} -> {self.state.value} (service recovered)")

    def get_state(self) -> Dict[str, Any]:
        """Get current state of the circuit breaker"""
        with self.lock:
            return {
                'name': self.name,
                'state': self.state.value,
                'failureCount': self.failure_count,
                'successCount': self.success_count,
                'totalCalls': self.total_calls,
                'totalSuccesses': self.total_successes,
                'totalFailures': self.total_failures,
                'totalRejections': self.total_rejections,
                'lastStateChange': self.last_state_change.isoformat(),
                'lastFailureTime': self.last_failure_time.isoformat() if self.last_failure_time else None
            }


class CircuitBreakerOpenException(Exception):
    """Exception raised when circuit breaker is OPEN"""
    pass


class CircuitBreakerManager:
    """
    Manages multiple circuit breakers for different services
    Provides a centralized interface for circuit breaker management
    """

    def __init__(self):
        self.breakers: Dict[str, CircuitBreaker] = {}
        self.lock = threading.RLock()

    def get_breaker(self, service_name: str, **kwargs) -> CircuitBreaker:
        """Get or create a circuit breaker for a service"""
        with self.lock:
            if service_name not in self.breakers:
                self.breakers[service_name] = CircuitBreaker(
                    name=service_name,
                    **kwargs
                )
            return self.breakers[service_name]

    def call_with_fallback(self,
                           service_name: str,
                           func: Callable,
                           fallback_func: Callable = None,
                           *args, **kwargs) -> Any:
        """
        Call a function with circuit breaker and fallback

        Args:
            service_name: Name of the service being called
            func: Function to execute
            fallback_func: Fallback function if circuit is open
            *args: Function arguments
            **kwargs: Function keyword arguments

        Returns:
            Function result or fallback result
        """
        breaker = self.get_breaker(service_name)

        try:
            return breaker.call(func, *args, **kwargs)
        except CircuitBreakerOpenException as e:
            print(f"[CIRCUIT BREAKER] Executing fallback for {service_name}")
            if fallback_func:
                return fallback_func(*args, **kwargs)
            else:
                raise e

    def get_all_breakers(self) -> Dict[str, Dict[str, Any]]:
        """Get status of all circuit breakers"""
        with self.lock:
            return {
                name: breaker.get_state()
                for name, breaker in self.breakers.items()
            }

    def reset_breaker(self, service_name: str) -> bool:
        """Manually reset a circuit breaker to CLOSED state"""
        with self.lock:
            if service_name in self.breakers:
                self.breakers[service_name]._close()
                return True
        return False


# Global circuit breaker manager
circuit_breaker_manager = CircuitBreakerManager()


def circuit_breaker(service_name: str, fallback: Callable = None):
    """
    Decorator for adding circuit breaker protection to functions

    Args:
        service_name: Name of the service being protected
        fallback: Fallback function if circuit opens

    Example:
        @circuit_breaker('grading-service')
        def get_student_grades(student_id):
            return requests.get(f"http://grading:5004/grades/{student_id}").json()
    """

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            return circuit_breaker_manager.call_with_fallback(
                service_name=service_name,
                func=func,
                fallback_func=fallback,
                *args,
                **kwargs
            )

        return wrapper

    return decorator


def make_resilient_request(service_name: str,
                           url: str,
                           method: str = 'GET',
                           fallback_response: Any = None,
                           timeout: int = 5,
                           **kwargs) -> Any:
    """
    Make an HTTP request with circuit breaker protection

    Args:
        service_name: Name of the service being called
        url: URL to request
        method: HTTP method
        fallback_response: Response to return if circuit is open
        timeout: Request timeout in seconds
        **kwargs: Additional requests arguments

    Returns:
        Response object or fallback response
    """

    def _request():
        response = requests.request(method, url, timeout=timeout, **kwargs)
        response.raise_for_status()
        return response

    def _fallback():
        print(f"[FALLBACK] Using fallback for {service_name}")
        return fallback_response

    try:
        response = circuit_breaker_manager.call_with_fallback(
            service_name=service_name,
            func=_request,
            fallback_func=_fallback if fallback_response else None
        )
        return response
    except CircuitBreakerOpenException:
        if fallback_response:
            return fallback_response
        else:
            raise


# Example usage for Student Service to call Grading Service
class ResilientGradingServiceClient:
    """Example of resilient client for Grading Service"""

    def __init__(self, grading_service_url: str):
        self.url = grading_service_url
        self.breaker = circuit_breaker_manager.get_breaker('grading-service')

    def get_student_grades(self, student_id: int):
        """Get grades with circuit breaker protection"""
        try:
            return self.breaker.call(
                self._fetch_grades,
                student_id
            )
        except CircuitBreakerOpenException:
            # Fallback: return cached grades or empty response
            return self._fallback_grades(student_id)

    def _fetch_grades(self, student_id: int):
        """Actual HTTP request to Grading Service"""
        response = requests.get(
            f"{self.url}/grades/student/{student_id}",
            timeout=5
        )
        response.raise_for_status()
        return response.json()

    def _fallback_grades(self, student_id: int):
        """Fallback response when Grading Service is unavailable"""
        print(f"[FALLBACK] Returning empty grades for student {student_id}")
        return {
            'studentId': student_id,
            'grades': [],
            'message': 'Grading service unavailable - cached data returned',
            'fallback': True
        }