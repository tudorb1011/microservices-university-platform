"""
Student Management Microservice - Enhanced with Service Discovery & Circuit Breaker
Database: SQLite
Port: 5001

Responsible for managing student data including personal data,
course grades retrieval, and registrations.

NEW FEATURES:
- Registers with Service Registry for dynamic discovery
- Uses Circuit Breaker for resilient calls to other services
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, request, jsonify
import sqlite3
import json
from datetime import datetime
import os
import requests
import logging
from typing import Dict, Optional, List

from service_registry import RegistryClient, registry
from circuit_breaker import circuit_breaker_manager, CircuitBreakerOpenException

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Service configuration
SERVICE_NAME = 'student-service'
INSTANCE_ID = 'student-service-instance-1'
SERVICE_HOST = 'localhost'
SERVICE_PORT = 5001
DATABASE = 'students.db'

# Initialize registry client
registry_client = RegistryClient(
    service_name=SERVICE_NAME,
    instance_id=INSTANCE_ID,
    host=SERVICE_HOST,
    port=SERVICE_PORT
)

# Circuit breaker for dependent services
grading_breaker = circuit_breaker_manager.get_breaker(
    'grading-service',
    failure_threshold=3,
    recovery_timeout=30,
    success_threshold=2
)

course_breaker = circuit_breaker_manager.get_breaker(
    'course-service',
    failure_threshold=3,
    recovery_timeout=30,
    success_threshold=2
)


class StudentDB:
    """Database operations for students"""

    @staticmethod
    def init_db():
        """Initialize database schema"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                date_of_birth TEXT,
                address TEXT,
                phone TEXT,
                enrollment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                enrollment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(id)
            )
        ''')

        conn.commit()
        conn.close()

    @staticmethod
    def create_student(email: str, first_name: str, last_name: str,
                      date_of_birth: str = None, address: str = None,
                      phone: str = None) -> Dict:
        """Create a new student"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO students (email, first_name, last_name, date_of_birth, address, phone)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (email, first_name, last_name, date_of_birth, address, phone))

            conn.commit()
            student_id = cursor.lastrowid

            logger.info(f"[STUDENT SERVICE] Created student {student_id}: {email}")

            return {
                'id': student_id,
                'email': email,
                'firstName': first_name,
                'lastName': last_name,
                'dateOfBirth': date_of_birth,
                'address': address,
                'phone': phone,
                'status': 'ACTIVE'
            }
        except sqlite3.IntegrityError:
            raise ValueError(f"Student with email {email} already exists")
        finally:
            conn.close()

    @staticmethod
    def get_student(student_id: int) -> Optional[Dict]:
        """Get student by ID"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM students WHERE id = ?', (student_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return {
            'id': row[0],
            'email': row[1],
            'firstName': row[2],
            'lastName': row[3],
            'dateOfBirth': row[4],
            'address': row[5],
            'phone': row[6],
            'enrollmentDate': row[7],
            'status': row[8]
        }

    @staticmethod
    def update_student(student_id: int, **kwargs) -> Optional[Dict]:
        """Update student information"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        # Build update query dynamically
        updates = []
        values = []

        for key, value in kwargs.items():
            if key in ['email', 'first_name', 'last_name', 'date_of_birth', 'address', 'phone']:
                updates.append(f'{key} = ?')
                values.append(value)

        if not updates:
            conn.close()
            return StudentDB.get_student(student_id)

        values.append(student_id)

        cursor.execute(
            f"UPDATE students SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            values
        )

        conn.commit()
        conn.close()

        logger.info(f"[STUDENT SERVICE] Updated student {student_id}")
        return StudentDB.get_student(student_id)

    @staticmethod
    def list_students(limit: int = 100, offset: int = 0) -> List[Dict]:
        """List all students"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM students ORDER BY id LIMIT ? OFFSET ?',
                      (limit, offset))
        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'id': row[0],
                'email': row[1],
                'firstName': row[2],
                'lastName': row[3],
                'dateOfBirth': row[4],
                'address': row[5],
                'phone': row[6],
                'status': row[8]
            }
            for row in rows
        ]

    @staticmethod
    def enroll_course(student_id: int, course_id: int) -> Dict:
        """Enroll student in a course"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO enrollments (student_id, course_id)
                VALUES (?, ?)
            ''', (student_id, course_id))

            conn.commit()
            conn.close()

            logger.info(f"[STUDENT SERVICE] Enrolled student {student_id} in course {course_id}")

            return {
                'studentId': student_id,
                'courseId': course_id,
                'status': 'ENROLLED'
            }
        except sqlite3.IntegrityError:
            conn.close()
            raise ValueError(f"Student {student_id} is already enrolled in course {course_id}")

    @staticmethod
    def get_student_enrollments(student_id: int) -> List[Dict]:
        """Get all courses a student is enrolled in"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM enrollments WHERE student_id = ?', (student_id,))
        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'enrollmentId': row[0],
                'studentId': row[1],
                'courseId': row[2],
                'enrollmentDate': row[3],
                'status': row[4]
            }
            for row in rows
        ]


# REST Endpoints

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'UP',
        'service': SERVICE_NAME,
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/students', methods=['GET'])
def list_students():
    """List all students"""
    try:
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)

        students = StudentDB.list_students(limit, offset)

        return jsonify({
            'students': students,
            'count': len(students),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/students', methods=['POST'])
def create_student():
    """Create a new student"""
    try:
        data = request.get_json()

        student = StudentDB.create_student(
            email=data['email'],
            first_name=data['firstName'],
            last_name=data['lastName'],
            date_of_birth=data.get('dateOfBirth'),
            address=data.get('address'),
            phone=data.get('phone')
        )

        return jsonify(student), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/students/<int:student_id>', methods=['GET'])
def get_student(student_id: int):
    """Get a specific student"""
    try:
        student = StudentDB.get_student(student_id)

        if not student:
            return jsonify({'error': f'Student {student_id} not found'}), 404

        return jsonify(student), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/students/<int:student_id>', methods=['PUT'])
def update_student(student_id: int):
    """Update student information"""
    try:
        data = request.get_json()

        student = StudentDB.update_student(
            student_id,
            email=data.get('email'),
            first_name=data.get('firstName'),
            last_name=data.get('lastName'),
            date_of_birth=data.get('dateOfBirth'),
            address=data.get('address'),
            phone=data.get('phone')
        )

        if not student:
            return jsonify({'error': f'Student {student_id} not found'}), 404

        return jsonify(student), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/students/<int:student_id>/enrollments', methods=['GET'])
def get_student_enrollments(student_id: int):
    """Get all courses a student is enrolled in"""
    try:
        enrollments = StudentDB.get_student_enrollments(student_id)

        return jsonify({
            'studentId': student_id,
            'enrollments': enrollments,
            'count': len(enrollments),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/students/<int:student_id>/enrollments', methods=['POST'])
def enroll_course(student_id: int):
    """Enroll student in a course"""
    try:
        data = request.get_json()
        course_id = data['courseId']

        # Verify student exists
        student = StudentDB.get_student(student_id)
        if not student:
            return jsonify({'error': f'Student {student_id} not found'}), 404

        # Verify course exists using circuit breaker
        try:
            course = course_breaker.call(
                lambda: _verify_course(course_id)
            )
            if not course:
                return jsonify({'error': f'Course {course_id} not found'}), 404
        except CircuitBreakerOpenException:
            logger.warning(f"[CIRCUIT BREAKER] Course service unavailable")
            return jsonify({
                'error': 'Course service unavailable',
                'message': 'Cannot verify course at this time',
                'fallback': True
            }), 503

        enrollment = StudentDB.enroll_course(student_id, course_id)
        return jsonify(enrollment), 201

    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/students/<int:student_id>/grades', methods=['GET'])
def get_student_grades(student_id: int):
    """Get all grades for a student using circuit breaker"""
    try:
        # Verify student exists
        student = StudentDB.get_student(student_id)
        if not student:
            return jsonify({'error': f'Student {student_id} not found'}), 404

        # Call Grading Service with circuit breaker protection
        try:
            grades = grading_breaker.call(
                lambda: _fetch_grades(student_id)
            )

            return jsonify({
                'studentId': student_id,
                'studentName': f"{student['firstName']} {student['lastName']}",
                'grades': grades.get('grades', []),
                'timestamp': datetime.now().isoformat()
            }), 200

        except CircuitBreakerOpenException:
            # Circuit is open - return fallback response
            logger.warning(f"[CIRCUIT BREAKER] Grading service unavailable for student {student_id}")
            return jsonify({
                'studentId': student_id,
                'studentName': f"{student['firstName']} {student['lastName']}",
                'grades': [],
                'message': 'Grading service is currently unavailable',
                'fallback': True,
                'status': 503
            }), 503

    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


# Helper functions for service calls

def _fetch_grades(student_id: int):
    """Fetch grades from Grading Service"""
    grading_url = registry.get_service_url('grading-service')

    if not grading_url:
        raise Exception("Grading service not found in registry")

    response = requests.get(
        f"{grading_url}/grades/student/{student_id}",
        timeout=5
    )
    response.raise_for_status()
    return response.json()


def _verify_course(course_id: int):
    """Verify course exists in Course Service"""
    course_url = registry.get_service_url('course-service')

    if not course_url:
        raise Exception("Course service not found in registry")

    response = requests.get(
        f"{course_url}/courses/{course_id}",
        timeout=5
    )
    response.raise_for_status()
    return response.json()


def start_service():
    """Start the Student Service and register with registry"""

    # Initialize database
    StudentDB.init_db()

    # Register with service registry
    registry_client.register(metadata={
        'type': 'Student Management',
        'description': 'Manages student data and enrollments'
    })

    print("\n" + "="*70)
    print("=" * 70)
    print("  STUDENT MANAGEMENT MICROSERVICE")
    print("=" * 70)
    print(f"  Service: {SERVICE_NAME}")
    print(f"  Instance: {INSTANCE_ID}")
    print(f"  Running on: http://{SERVICE_HOST}:{SERVICE_PORT}")
    print(f"  Database: {DATABASE}")
    print("\n  Endpoints:")
    print("    - GET  /health")
    print("    - GET  /students")
    print("    - POST /students")
    print("    - GET  /students/<id>")
    print("    - PUT  /students/<id>")
    print("    - GET  /students/<id>/enrollments")
    print("    - POST /students/<id>/enrollments")
    print("    - GET  /students/<id>/grades (with Circuit Breaker)")
    print("\n  Dependencies:")
    print("    - Grading Service (circuit breaker enabled)")
    print("    - Course Service (circuit breaker enabled)")
    print("=" * 70)
    print("=" * 70 + "\n")

    try:
        app.run(host=SERVICE_HOST, port=SERVICE_PORT, debug=False)
    finally:
        # Deregister when shutting down
        registry_client.deregister()


if __name__ == '__main__':
    start_service()