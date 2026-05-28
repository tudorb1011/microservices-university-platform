#!/usr/bin/env python3
"""
Test Script for University Microservices
This script tests all microservices and their interactions
"""

import requests
import json
import sys

# Service URLs
STUDENT_SERVICE = "http://localhost:5001"
PROFESSOR_SERVICE = "http://localhost:5002"
COURSE_SERVICE = "http://localhost:5003"
GRADING_SERVICE = "http://localhost:5004"

# Colors for terminal output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    RESET = '\033[0m'
    BOLD = '\033[1m'


def print_header(text):
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text:^60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.RESET}\n")


def print_success(text):
    print(f"{Colors.GREEN}✓ {text}{Colors.RESET}")


def print_error(text):
    print(f"{Colors.RED}✗ {text}{Colors.RESET}")


def print_info(text):
    print(f"{Colors.YELLOW}→ {text}{Colors.RESET}")


def test_health_checks():
    """Test health check endpoints for all services"""
    print_header("Health Checks")
    
    services = [
        ("Student Service", STUDENT_SERVICE),
        ("Professor Service", PROFESSOR_SERVICE),
        ("Course Service", COURSE_SERVICE),
        ("Grading Service", GRADING_SERVICE)
    ]
    
    all_healthy = True
    for name, url in services:
        try:
            response = requests.get(f"{url}/health", timeout=5)
            if response.status_code == 200:
                data = response.json()
                print_success(f"{name}: {data['status']} (database: {data['database']})")
            else:
                print_error(f"{name}: Status code {response.status_code}")
                all_healthy = False
        except requests.RequestException as e:
            print_error(f"{name}: Connection failed - {str(e)}")
            all_healthy = False
    
    return all_healthy


def create_test_data():
    """Create test data in all services"""
    print_header("Creating Test Data")
    
    created_ids = {}
    
    # 1. Create a Professor
    print_info("Creating professor...")
    professor_data = {
        "first_name": "Dr. Maria",
        "last_name": "Johnson",
        "email": "maria.johnson@university.edu",
        "department": "Computer Science",
        "title": "Associate Professor",
        "office_location": "Building A, Room 215",
        "phone": "+1-555-0123",
        "specialization": "Artificial Intelligence"
    }
    
    try:
        response = requests.post(
            f"{PROFESSOR_SERVICE}/professors",
            json=professor_data
        )
        if response.status_code == 201:
            professor = response.json()
            created_ids['professor_id'] = professor['id']
            print_success(f"Professor created: ID={professor['id']}, Name={professor['first_name']} {professor['last_name']}")
        else:
            print_error(f"Failed to create professor: {response.json()}")
    except Exception as e:
        print_error(f"Error creating professor: {e}")
    
    # 2. Create a Course
    print_info("Creating course...")
    course_data = {
        "course_code": "CS301",
        "title": "Introduction to Artificial Intelligence",
        "description": "Fundamentals of AI including search, reasoning, and machine learning",
        "credits": 4,
        "department": "Computer Science",
        "level": "undergraduate",
        "semester": "Fall",
        "max_students": 40
    }
    
    try:
        response = requests.post(
            f"{COURSE_SERVICE}/courses",
            json=course_data
        )
        if response.status_code == 201:
            course = response.json()
            created_ids['course_id'] = course['id']
            print_success(f"Course created: ID={course['id']}, Code={course['course_code']}, Title={course['title']}")
        else:
            print_error(f"Failed to create course: {response.json()}")
    except Exception as e:
        print_error(f"Error creating course: {e}")
    
    # 3. Create Students
    print_info("Creating students...")
    students_data = [
        {
            "first_name": "Alice",
            "last_name": "Williams",
            "email": "alice.williams@university.edu",
            "date_of_birth": "2001-05-15",
            "enrollment_year": 2022,
            "major": "Computer Science"
        },
        {
            "first_name": "Bob",
            "last_name": "Brown",
            "email": "bob.brown@university.edu",
            "date_of_birth": "2000-11-20",
            "enrollment_year": 2021,
            "major": "Computer Science"
        },
        {
            "first_name": "Charlie",
            "last_name": "Davis",
            "email": "charlie.davis@university.edu",
            "date_of_birth": "2002-03-08",
            "enrollment_year": 2023,
            "major": "Data Science"
        }
    ]
    
    created_ids['student_ids'] = []
    for student in students_data:
        try:
            response = requests.post(
                f"{STUDENT_SERVICE}/students",
                json=student
            )
            if response.status_code == 201:
                s = response.json()
                created_ids['student_ids'].append(s['id'])
                print_success(f"Student created: ID={s['id']}, Name={s['first_name']} {s['last_name']}")
            else:
                print_error(f"Failed to create student: {response.json()}")
        except Exception as e:
            print_error(f"Error creating student: {e}")
    
    return created_ids


def test_service_interactions(created_ids):
    """Test inter-service communication"""
    print_header("Testing Service Interactions")
    
    professor_id = created_ids.get('professor_id')
    course_id = created_ids.get('course_id')
    student_ids = created_ids.get('student_ids', [])
    
    # 1. Assign Professor to Course
    print_info("Assigning professor to course...")
    if professor_id and course_id:
        try:
            response = requests.post(
                f"{COURSE_SERVICE}/courses/{course_id}/assign-professor",
                json={"professor_id": professor_id}
            )
            if response.status_code == 200:
                print_success(f"Professor {professor_id} assigned to Course {course_id}")
            else:
                print_error(f"Failed to assign professor: {response.json()}")
        except Exception as e:
            print_error(f"Error assigning professor: {e}")
    
    # 2. Enroll Students in Course
    print_info("Enrolling students in course...")
    for student_id in student_ids:
        try:
            response = requests.post(
                f"{COURSE_SERVICE}/courses/{course_id}/enroll",
                json={"student_id": student_id}
            )
            if response.status_code == 201:
                print_success(f"Student {student_id} enrolled in Course {course_id}")
            else:
                print_error(f"Failed to enroll student {student_id}: {response.json()}")
        except Exception as e:
            print_error(f"Error enrolling student: {e}")
    
    # 3. Create Grades via Grading Service
    print_info("Creating grades for students...")
    grades = [85.5, 92.0, 78.0]
    for i, student_id in enumerate(student_ids):
        grade_data = {
            "student_id": student_id,
            "course_id": course_id,
            "professor_id": professor_id,
            "grade_value": grades[i],
            "semester": "Fall",
            "academic_year": "2024",
            "exam_type": "final",
            "comments": f"Grade for student {student_id}"
        }
        
        try:
            response = requests.post(
                f"{GRADING_SERVICE}/grades",
                json=grade_data
            )
            if response.status_code == 201:
                grade = response.json()
                print_success(f"Grade created: Student {student_id}, Value={grade['grade_value']}, Letter={grade['grade_letter']}")
            else:
                print_error(f"Failed to create grade: {response.json()}")
        except Exception as e:
            print_error(f"Error creating grade: {e}")
    
    # 4. Test Cross-Service Data Retrieval
    print_info("\nTesting cross-service data retrieval...")
    
    # Get student grades (Student Service calls Grading Service)
    if student_ids:
        try:
            response = requests.get(f"{STUDENT_SERVICE}/students/{student_ids[0]}/grades")
            if response.status_code == 200:
                data = response.json()
                print_success(f"Retrieved grades for student {student_ids[0]}: {len(data.get('grades', []))} grade(s)")
            else:
                print_error(f"Failed to get student grades: {response.json()}")
        except Exception as e:
            print_error(f"Error getting student grades: {e}")
    
    # Get professor courses (Professor Service calls Course Service)
    if professor_id:
        try:
            response = requests.get(f"{PROFESSOR_SERVICE}/professors/{professor_id}/courses")
            if response.status_code == 200:
                data = response.json()
                print_success(f"Retrieved courses for professor {professor_id}: {len(data.get('courses', []))} course(s)")
            else:
                print_error(f"Failed to get professor courses: {response.json()}")
        except Exception as e:
            print_error(f"Error getting professor courses: {e}")
    
    # Get course students
    if course_id:
        try:
            response = requests.get(f"{COURSE_SERVICE}/courses/{course_id}/students")
            if response.status_code == 200:
                data = response.json()
                print_success(f"Retrieved students for course {course_id}: {data['total_enrolled']} student(s)")
            else:
                print_error(f"Failed to get course students: {response.json()}")
        except Exception as e:
            print_error(f"Error getting course students: {e}")
    
    # Get course statistics from Grading Service
    if course_id:
        try:
            response = requests.get(f"{GRADING_SERVICE}/grades/course/{course_id}")
            if response.status_code == 200:
                data = response.json()
                stats = data.get('statistics', {})
                print_success(f"Course {course_id} statistics: Average={stats.get('average', 'N/A')}, Pass Rate={stats.get('pass_rate', 'N/A')}%")
            else:
                print_error(f"Failed to get course statistics: {response.json()}")
        except Exception as e:
            print_error(f"Error getting course statistics: {e}")


def test_update_operations(created_ids):
    """Test update operations"""
    print_header("Testing Update Operations")
    
    student_ids = created_ids.get('student_ids', [])
    professor_id = created_ids.get('professor_id')
    
    # Update student
    if student_ids:
        print_info("Updating student information...")
        try:
            response = requests.put(
                f"{STUDENT_SERVICE}/students/{student_ids[0]}",
                json={"phone": "+1-555-9999", "address": "456 New Address St"}
            )
            if response.status_code == 200:
                student = response.json()
                print_success(f"Student {student_ids[0]} updated: phone={student['phone']}")
            else:
                print_error(f"Failed to update student: {response.json()}")
        except Exception as e:
            print_error(f"Error updating student: {e}")
    
    # Update professor
    if professor_id:
        print_info("Updating professor information...")
        try:
            response = requests.put(
                f"{PROFESSOR_SERVICE}/professors/{professor_id}",
                json={"title": "Full Professor", "office_location": "Building B, Room 301"}
            )
            if response.status_code == 200:
                professor = response.json()
                print_success(f"Professor {professor_id} updated: title={professor['title']}")
            else:
                print_error(f"Failed to update professor: {response.json()}")
        except Exception as e:
            print_error(f"Error updating professor: {e}")
    
    # Update grade
    print_info("Updating grade (with history tracking)...")
    try:
        response = requests.get(f"{GRADING_SERVICE}/grades")
        if response.status_code == 200:
            grades = response.json()
            if grades:
                grade_id = grades[0]['id']
                response = requests.put(
                    f"{GRADING_SERVICE}/grades/{grade_id}",
                    json={
                        "grade_value": 88.0,
                        "comments": "Grade updated after review",
                        "change_reason": "Extra credit applied"
                    }
                )
                if response.status_code == 200:
                    grade = response.json()
                    print_success(f"Grade {grade_id} updated: value={grade['grade_value']}")
                    
                    # Check grade history
                    response = requests.get(f"{GRADING_SERVICE}/grades/{grade_id}/history")
                    if response.status_code == 200:
                        history = response.json()
                        print_success(f"Grade history entries: {len(history.get('history', []))}")
                else:
                    print_error(f"Failed to update grade: {response.json()}")
    except Exception as e:
        print_error(f"Error updating grade: {e}")


def run_all_tests():
    """Run all tests"""
    print(f"\n{Colors.BOLD}University Microservices - Integration Test Suite{Colors.RESET}")
    print(f"{'='*60}\n")
    
    # Check if services are running
    if not test_health_checks():
        print_error("\nSome services are not healthy. Please start all services first.")
        print_info("Start each service in a separate terminal:")
        print_info("  Terminal 1: cd student_service && python app.py")
        print_info("  Terminal 2: cd professor_service && python app.py")
        print_info("  Terminal 3: cd course_service && python app.py")
        print_info("  Terminal 4: cd grading_service && python app.py")
        sys.exit(1)
    
    # Create test data
    created_ids = create_test_data()
    
    if not created_ids:
        print_error("Failed to create test data")
        sys.exit(1)
    
    # Test interactions
    test_service_interactions(created_ids)
    
    # Test updates
    test_update_operations(created_ids)
    
    print_header("Test Summary")
    print_success("All tests completed!")
    print(f"\n{Colors.YELLOW}You can now explore the APIs using Postman or curl.{Colors.RESET}")
    print(f"\n{Colors.YELLOW}Example curl commands:{Colors.RESET}")
    print(f"  curl http://localhost:5001/students")
    print(f"  curl http://localhost:5002/professors")
    print(f"  curl http://localhost:5003/courses")
    print(f"  curl http://localhost:5004/grades")


if __name__ == "__main__":
    run_all_tests()
