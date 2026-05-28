"""
API Gateway
- Routes client requests to appropriate microservices
- Integrates with Service Registry for dynamic routing
- Provides centralized entry point for all client requests
- Similar to Spring Cloud Gateway

Port: 5000
"""

from flask import Flask, request, jsonify
from functools import wraps
import requests
from typing import Optional, Dict, Tuple
import logging
from datetime import datetime

from service_registry import registry, RegistryClient
from circuit_breaker import circuit_breaker_manager, make_resilient_request

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Gateway configuration
GATEWAY_HOST = 'localhost'
GATEWAY_PORT = 8000

# Service mapping for routing
SERVICE_ROUTES = {
    '/students': 'student-service',
    '/professors': 'professor-service',
    '/courses': 'course-service',
    '/grades': 'grading-service',
}

REQUEST_TIMEOUT = 5  # seconds


class GatewayConfig:
    """Configuration for the API Gateway"""

    # Paths that don't require service lookup (local to gateway)
    LOCAL_PATHS = [
        '/health',
        '/registry',
        '/registry/services',
        '/circuit-breakers',
        '/gateway-info'
    ]

    # Default response when service is unavailable
    @staticmethod
    def get_unavailable_response(service_name: str):
        return {
            'error': 'Service Unavailable',
            'service': service_name,
            'message': f'The {service_name} is currently unavailable. Circuit breaker is open.',
            'status': 503,
            'fallback': True
        }


def find_service_name(path: str) -> Optional[str]:
    """
    Find the service name based on request path

    Args:
        path: Request path

    Returns:
        Service name or None if not found
    """
    for route_prefix, service_name in SERVICE_ROUTES.items():
        if path.startswith(route_prefix):
            return service_name
    return None


def get_service_url(service_name: str) -> Optional[str]:
    """
    Get service URL from registry using service discovery

    Args:
        service_name: Name of the service

    Returns:
        Service URL or None if not available
    """
    url = registry.get_service_url(service_name)
    if url:
        logger.info(f"[DISCOVERY] Found {service_name} at {url}")
    else:
        logger.warning(f"[DISCOVERY] Service {service_name} not found in registry")
    return url


def route_with_circuit_breaker(method: str, url: str,
                              service_name: str,
                              timeout: int = REQUEST_TIMEOUT,
                              **kwargs) -> requests.Response:
    """
    Make a request to a microservice with circuit breaker protection

    Args:
        method: HTTP method
        url: Target URL
        service_name: Name of the service being called
        timeout: Request timeout
        **kwargs: Additional requests arguments

    Returns:
        Response object
    """
    def _make_request():
        response = requests.request(method, url, timeout=timeout, **kwargs)
        response.raise_for_status()
        return response

    breaker = circuit_breaker_manager.get_breaker(service_name)

    try:
        return breaker.call(_make_request)
    except Exception as e:
        logger.error(f"[ROUTING ERROR] Failed to reach {service_name}: {str(e)}")
        raise


@app.before_request
def log_request():
    """Log incoming requests"""
    logger.info(f"[GATEWAY] {request.method} {request.path}")


@app.after_request
def set_cors_headers(response):
    """Add CORS headers to response"""
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, PATCH, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return response


@app.route('/health', methods=['GET'])
def health():
    """Gateway health check endpoint"""
    return jsonify({
        'status': 'UP',
        'service': 'API Gateway',
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/gateway-info', methods=['GET'])
def gateway_info():
    """Get gateway information"""
    return jsonify({
        'name': 'University Microservices API Gateway',
        'host': GATEWAY_HOST,
        'port': GATEWAY_PORT,
        'timestamp': datetime.now().isoformat(),
        'serviceRoutes': SERVICE_ROUTES,
        'registeredServices': len(registry.services),
        'discoveredServices': len([s for s in registry.services.values() if s])
    }), 200


@app.route('/registry', methods=['GET'])
def get_registry():
    """Get registry information"""
    registry_info = registry.list_all_services()

    services_summary = {
        service_name: {
            'count': len(instances),
            'instances': [
                {
                    'instanceId': inst['instanceId'],
                    'url': inst['url'],
                    'status': inst['status'],
                    'lastHeartbeat': inst['lastHeartbeat']
                }
                for inst in instances
            ]
        }
        for service_name, instances in registry_info.items()
    }

    return jsonify({
        'timestamp': datetime.now().isoformat(),
        'totalServices': len(registry_info),
        'services': services_summary
    }), 200


@app.route('/registry/services', methods=['GET'])
def list_services():
    """List all discovered services"""
    services = list(registry.services.keys())
    return jsonify({
        'services': services,
        'count': len(services),
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/circuit-breakers', methods=['GET'])
def get_circuit_breakers():
    """Get status of all circuit breakers"""
    breakers = circuit_breaker_manager.get_all_breakers()
    return jsonify({
        'circuitBreakers': breakers,
        'totalBreakers': len(breakers),
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/circuit-breakers/<service_name>/reset', methods=['POST'])
def reset_circuit_breaker(service_name: str):
    """Manually reset a circuit breaker"""
    if circuit_breaker_manager.reset_breaker(service_name):
        return jsonify({
            'message': f'Circuit breaker for {service_name} reset to CLOSED',
            'service': service_name,
            'timestamp': datetime.now().isoformat()
        }), 200
    else:
        return jsonify({
            'error': 'Circuit breaker not found',
            'service': service_name
        }), 404


# Dynamic routing for microservices
@app.route('/<path:path>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'])
def route_request(path: str):
    """
    Main routing function - routes requests to appropriate microservices
    Uses service discovery for dynamic routing
    """
    # Reconstruct full path
    full_path = '/' + path

    # Find service
    service_name = find_service_name(full_path)

    if not service_name:
        return jsonify({
            'error': 'Not Found',
            'message': f'No service found for path: {full_path}',
            'availableRoutes': list(SERVICE_ROUTES.keys())
        }), 404

    # Discover service from registry
    service_url = get_service_url(service_name)

    if not service_url:
        logger.warning(f"[ROUTING] Service {service_name} not discovered")
        return jsonify(GatewayConfig.get_unavailable_response(service_name)), 503

    # Construct target URL
    # The full path already includes the prefix (e.g., /students, /professors)
    # We pass it as-is to the service
    target_url = service_url + full_path

    # Add query parameters
    if request.query_string:
        target_url += '?' + request.query_string.decode('utf-8')

    logger.info(f"[ROUTING] {service_name}: {request.method} {target_url}")

    try:
        # Prepare headers
        headers = dict(request.headers)
        headers.pop('Host', None)  # Remove Host header

        # Prepare request kwargs
        kwargs = {
            'timeout': REQUEST_TIMEOUT,
            'headers': headers
        }

        # Add body if applicable - only use json for POST/PUT/PATCH with JSON content
        if request.method in ['POST', 'PUT', 'PATCH'] and request.is_json:
            kwargs['json'] = request.get_json()
        elif request.method in ['POST', 'PUT', 'PATCH'] and request.data:
            kwargs['data'] = request.data

        # Make resilient request with circuit breaker
        response = route_with_circuit_breaker(
            method=request.method,
            url=target_url,
            service_name=service_name,
            **kwargs
        )

        # Return response from microservice
        return jsonify(response.json()), response.status_code

    except requests.exceptions.Timeout:
        logger.error(f"[TIMEOUT] Request to {service_name} timed out")
        return jsonify({
            'error': 'Request Timeout',
            'message': f'The {service_name} did not respond in time',
            'service': service_name,
            'status': 504
        }), 504

    except requests.exceptions.ConnectionError:
        logger.error(f"[CONNECTION ERROR] Could not connect to {service_name}")
        return jsonify(GatewayConfig.get_unavailable_response(service_name)), 503

    except Exception as e:
        logger.error(f"[ROUTING ERROR] {service_name}: {str(e)}")
        return jsonify({
            'error': 'Internal Server Error',
            'message': str(e),
            'service': service_name,
            'status': 500
        }), 500


@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors"""
    return jsonify({
        'error': 'Not Found',
        'message': 'Endpoint not found',
        'availableRoutes': list(SERVICE_ROUTES.keys()),
        'gatewayEndpoints': [
            '/health',
            '/gateway-info',
            '/registry',
            '/registry/services',
            '/circuit-breakers',
            '/circuit-breakers/<service>/reset'
        ]
    }), 404


@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors"""
    return jsonify({
        'error': 'Internal Server Error',
        'message': str(error)
    }), 500


def start_gateway():
    """Start the API Gateway"""
    print("\n" + "="*70)
    print("=" * 70)
    print("  UNIVERSITY MICROSERVICES API GATEWAY")
    print("=" * 70)
    print(f"  Running on: http://{GATEWAY_HOST}:{GATEWAY_PORT}")
    print("  Endpoints:")
    print("    - GET  /health                         -> Gateway health check")
    print("    - GET  /gateway-info                   -> Gateway information")
    print("    - GET  /registry                       -> Service registry status")
    print("    - GET  /registry/services              -> List all discovered services")
    print("    - GET  /circuit-breakers               -> Circuit breaker status")
    print("    - POST /circuit-breakers/<service>/reset -> Reset circuit breaker")
    print("\n  Service Routes:")
    for prefix, service_name in SERVICE_ROUTES.items():
        print(f"    - {prefix:<20} -> {service_name}")
    print("=" * 70)
    print("=" * 70 + "\n")

    app.run(host='0.0.0.0', port=GATEWAY_PORT, debug=False)


if __name__ == '__main__':
    start_gateway()