"""
Integration Test Script for University Microservices
Demonstrates:
1. Service Discovery (Service Registry)
2. API Gateway with dynamic routing
3. Circuit Breaker pattern for resilience
4. Service-to-service communication

Run this script after starting all services:
- python api_gateway.py
- python student_service_enhanced.py
- python professor_service_enhanced.py
- python course_service_enhanced.py
- python grading_service_enhanced.py
"""

import requests
import json
import time
from typing import Dict, Any
import subprocess
import signal
import sys

# Configuration
GATEWAY_URL = "http://localhost:8000"
STUDENT_URL = "http://localhost:5001"
PROFESSOR_URL = "http://localhost:5002"
COURSE_URL = "http://localhost:5003"
GRADING_URL = "http://localhost:5004"

# Test tracking
test_results = []
tests_passed = 0
tests_failed = 0


def print_section(title: str):
    """Print a section header"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def print_test(test_name: str, status: str, details: str = ""):
    """Print test result"""
    status_symbol = "✓" if status == "PASS" else "✗"
    print(f"{status_symbol} {test_name}: {status}")
    if details:
        print(f"  {details}")


def make_request(method: str, url: str, data: Dict = None, expected_status: int = None) -> Dict[str, Any]:
    """Make HTTP request and return response"""
    try:
        if method == 'GET':
            response = requests.get(url, timeout=5)
        elif method == 'POST':
            response = requests.post(url, json=data, timeout=5)
        elif method == 'PUT':
            response = requests.put(url, json=data, timeout=5)
        elif method == 'DELETE':
            response = requests.delete(url, timeout=5)
        else:
            return {'error': f'Unknown method {method}'}

        try:
            result = {
                'status': response.status_code,
                'data': response.json()
            }
        except:
            result = {
                'status': response.status_code,
                'data': response.text
            }

        return result
    except requests.exceptions.ConnectionError as e:
        return {'error': f'Connection error: {str(e)}'}
    except requests.exceptions.Timeout:
        return {'error': 'Request timeout'}
    except Exception as e:
        return {'error': str(e)}


def test_gateway_health():
    """Test API Gateway health"""
    print_section("TEST 1: API Gateway Health Check")

    response = make_request('GET', f"{GATEWAY_URL}/health")

    if 'error' not in response and response['status'] == 200:
        print_test("Gateway Health", "PASS", f"Status: {response['data']['status']}")
        return True
    else:
        print_test("Gateway Health", "FAIL", f"Error: {response.get('error', 'Unknown')}")
        return False


def test_gateway_info():
    """Test gateway info endpoint"""
    print_section("TEST 2: Gateway Information")

    response = make_request('GET', f"{GATEWAY_URL}/gateway-info")

    if 'error' not in response and response['status'] == 200:
        data = response['data']
        print_test("Gateway Info", "PASS",
                   f"Routes: {len(data['serviceRoutes'])}, Discovered: {data['discoveredServices']}")
        return True
    else:
        print_test("Gateway Info", "FAIL")
        return False


def test_service_discovery():
    """Test service registry and discovery"""
    print_section("TEST 3: Service Discovery")

    response = make_request('GET', f"{GATEWAY_URL}/registry/services")

    if 'error' not in response and response['status'] == 200:
        services = response['data']['services']
        print_test("List Services", "PASS", f"Discovered {len(services)} services: {', '.join(services)}")

        # Check registry detail
        response = make_request('GET', f"{GATEWAY_URL}/registry")
        if 'error' not in response and response['status'] == 200:
            print_test("Registry Details", "PASS", f"Services registered: {response['data']['totalServices']}")
            return True

    print_test("Service Discovery", "FAIL")
    return False


def test_student_service():
    """Test Student Service through Gateway"""
    print_section("TEST 4: Student Service (via Gateway)")

    # Create a student
    student_data = {
        'email': 'student1@university.edu',
        'firstName': 'John',
        'lastName': 'Doe',
        'dateOfBirth': '2000-01-15',
        'address': '123 Main St',
        'phone': '555-1234'
    }

    response = make_request('POST', f"{GATEWAY_URL}/students", student_data)

    if 'error' not in response and response['status'] == 201:
        student_id = response['data']['id']
        print_test("Create Student", "PASS", f"Student ID: {student_id}")

        # Get student
        response = make_request('GET', f"{GATEWAY_URL}/students/{student_id}")
        if 'error' not in response and response['status'] == 200:
            print_test("Get Student", "PASS", f"Name: {response['data']['firstName']} {response['data']['lastName']}")
            return student_id

    print_test("Student Service", "FAIL")
    return None


def test_course_service():
    """Test Course Service through Gateway"""
    print_section("TEST 5: Course Service (via Gateway)")

    # Create a course
    course_data = {
        'code': 'CS101',
        'title': 'Introduction to Computer Science',
        'description': 'Basic concepts of CS',
        'credits': 3,
        'semester': 'Fall2024',
        'capacity': 30
    }

    response = make_request('POST', f"{GATEWAY_URL}/courses", course_data)

    if 'error' not in response and response['status'] == 201:
        course_id = response['data']['id']
        print_test("Create Course", "PASS", f"Course ID: {course_id}")

        # Get course
        response = make_request('GET', f"{GATEWAY_URL}/courses/{course_id}")
        if 'error' not in response and response['status'] == 200:
            print_test("Get Course", "PASS", f"Title: {response['data']['title']}")
            return course_id

    print_test("Course Service", "FAIL")
    return None


def test_professor_service():
    """Test Professor Service through Gateway"""
    print_section("TEST 6: Professor Service (via Gateway)")

    # Create a professor
    professor_data = {
        'email': 'prof1@university.edu',
        'firstName': 'Jane',
        'lastName': 'Smith',
        'specialization': 'Computer Science',
        'department': 'Engineering',
        'phone': '555-5678'
    }

    response = make_request('POST', f"{GATEWAY_URL}/professors", professor_data)

    if 'error' not in response and response['status'] == 201:
        professor_id = response['data']['id']
        print_test("Create Professor", "PASS", f"Professor ID: {professor_id}")

        # Get professor
        response = make_request('GET', f"{GATEWAY_URL}/professors/{professor_id}")
        if 'error' not in response and response['status'] == 200:
            print_test("Get Professor", "PASS", f"Name: {response['data']['firstName']} {response['data']['lastName']}")
            return professor_id

    print_test("Professor Service", "FAIL")
    return None


def test_grading_service():
    """Test Grading Service"""
    print_section("TEST 7: Grading Service")

    # Create a grade
    grade_data = {
        'studentId': 1,
        'courseId': 1,
        'score': 85.5,
        'submissionDate': '2024-12-01'
    }

    response = make_request('POST', f"{GRADING_URL}/grades", grade_data)

    if 'error' not in response and response['status'] == 201:
        grade_id = response['data']['id']
        print_test("Add Grade", "PASS", f"Grade ID: {grade_id}, Score: {response['data']['score']}")
        return grade_id
    else:
        print_test("Add Grade", "FAIL", str(response))
        return None


def test_service_to_service_communication(student_id: int, course_id: int):
    """Test service-to-service communication"""
    print_section("TEST 8: Service-to-Service Communication")

    # Enroll student in course through Student Service
    enrollment_data = {'courseId': course_id}

    response = make_request('POST', f"{GATEWAY_URL}/students/{student_id}/enrollments", enrollment_data)

    if 'error' not in response and response['status'] == 201:
        print_test("Service Communication", "PASS", f"Student {student_id} enrolled in course {course_id}")
        return True
    else:
        print_test("Service Communication", "FAIL", str(response))
        return False


def test_circuit_breaker():
    """Test circuit breaker status"""
    print_section("TEST 9: Circuit Breaker Status")

    response = make_request('GET', f"{GATEWAY_URL}/circuit-breakers")

    if 'error' not in response and response['status'] == 200:
        breakers = response['data']['circuitBreakers']
        print_test("Circuit Breaker Status", "PASS", f"Breakers: {len(breakers)}")

        for name, breaker_info in breakers.items():
            state = breaker_info['state']
            print(f"  - {name}: {state}")

        return True
    else:
        print_test("Circuit Breaker Status", "FAIL")
        return False


def simulate_service_failure():
    """Simulate a service failure to test circuit breaker"""
    print_section("TEST 10: Circuit Breaker - Simulate Failure")

    print("\nManually stop the Grading Service (Ctrl+C in its terminal)")
    print("Press Enter when stopped...")
    input()

    # Try to get student grades (should trigger circuit breaker)
    response = make_request('GET', f"{GATEWAY_URL}/students/1/grades")

    if 'error' not in response:
        if 'fallback' in response['data'] or response['status'] == 503:
            print_test("Circuit Breaker Open", "PASS", "Fallback response triggered")

            # Check circuit breaker status
            response = make_request('GET', f"{GATEWAY_URL}/circuit-breakers")
            if response['status'] == 200:
                breaker = response['data']['circuitBreakers'].get('grading-service')
                if breaker and breaker['state'] == 'OPEN':
                    print_test("Circuit Breaker State", "PASS", f"State: {breaker['state']}")
                    return True

    print_test("Circuit Breaker Failure", "FAIL")
    return False


def run_all_tests():
    """Run all integration tests"""
    global tests_passed, tests_failed

    print("\n" + "#" * 70)
    print("# UNIVERSITY MICROSERVICES - INTEGRATION TESTS")
    print("#" * 70)

    # Wait for services to start
    print("\nWaiting for services to start (10 seconds)...")
    time.sleep(10)

    tests = [
        ("Gateway Health", test_gateway_health),
        ("Gateway Info", test_gateway_info),
        ("Service Discovery", test_service_discovery),
    ]

    # Run initial tests
    for test_name, test_func in tests:
        try:
            if test_func():
                tests_passed += 1
            else:
                tests_failed += 1
        except Exception as e:
            print_test(test_name, "ERROR", str(e))
            tests_failed += 1

    # Test services and get IDs
    student_id = test_student_service()
    course_id = test_course_service()
    professor_id = test_professor_service()

    if student_id and course_id and professor_id:
        tests_passed += 3
    else:
        tests_failed += 3

    # Test Grading Service
    if test_grading_service():
        tests_passed += 1
    else:
        tests_failed += 1

    # Test service-to-service communication
    if student_id and course_id:
        if test_service_to_service_communication(student_id, course_id):
            tests_passed += 1
        else:
            tests_failed += 1

    # Test circuit breaker
    if test_circuit_breaker():
        tests_passed += 1
    else:
        tests_failed += 1

    # Test failure simulation
    print("\n" + "=" * 70)
    print("OPTIONAL: Circuit Breaker Failure Simulation")
    print("=" * 70)
    response = input("\nWould you like to test circuit breaker with a service failure? (y/n): ")

    if response.lower() == 'y':
        if simulate_service_failure():
            tests_passed += 1
        else:
            tests_failed += 1

    # Print summary
    print_section("TEST SUMMARY")
    print(f"Total Tests: {tests_passed + tests_failed}")
    print(f"Passed: {tests_passed}")
    print(f"Failed: {tests_failed}")
    print(f"Success Rate: {(tests_passed / (tests_passed + tests_failed) * 100):.1f}%")


if __name__ == '__main__':
    try:
        run_all_tests()
    except KeyboardInterrupt:
        print("\n\nTests interrupted by user")
        sys.exit(0)