"""
Course Management Microservice - Enhanced with Service Discovery
Database: SQLite
Port: 5003

Responsible for managing curricula and course information.
Integrates with Service Registry for dynamic discovery.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, request, jsonify
import sqlite3
from datetime import datetime
import logging

from service_registry import RegistryClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Service configuration
SERVICE_NAME = 'course-service'
INSTANCE_ID = 'course-service-instance-1'
SERVICE_HOST = 'localhost'
SERVICE_PORT = 5003
DATABASE = 'courses.db'

# Initialize registry client
registry_client = RegistryClient(
    service_name=SERVICE_NAME,
    instance_id=INSTANCE_ID,
    host=SERVICE_HOST,
    port=SERVICE_PORT
)


class CourseDB:
    """Database operations for courses"""

    @staticmethod
    def init_db():
        """Initialize database schema"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                credits INTEGER DEFAULT 3,
                professor_id INTEGER,
                semester TEXT,
                capacity INTEGER DEFAULT 30,
                enrolled INTEGER DEFAULT 0,
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS course_prerequisites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                prerequisite_course_id INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (course_id) REFERENCES courses(id),
                FOREIGN KEY (prerequisite_course_id) REFERENCES courses(id)
            )
        ''')

        conn.commit()
        conn.close()

    @staticmethod
    def create_course(code: str, title: str, description: str = None,
                     credits: int = 3, semester: str = None,
                     capacity: int = 30, professor_id: int = None) -> dict:
        """Create a new course"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO courses (code, title, description, credits, semester, capacity, professor_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (code, title, description, credits, semester, capacity, professor_id))

            conn.commit()
            course_id = cursor.lastrowid

            logger.info(f"[COURSE SERVICE] Created course {course_id}: {code} - {title}")

            return {
                'id': course_id,
                'code': code,
                'title': title,
                'description': description,
                'credits': credits,
                'semester': semester,
                'capacity': capacity,
                'enrolled': 0,
                'professorId': professor_id,
                'status': 'ACTIVE'
            }
        except sqlite3.IntegrityError:
            raise ValueError(f"Course with code {code} already exists")
        finally:
            conn.close()

    @staticmethod
    def get_course(course_id: int) -> dict:
        """Get a specific course"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM courses WHERE id = ?', (course_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return {
            'id': row[0],
            'code': row[1],
            'title': row[2],
            'description': row[3],
            'credits': row[4],
            'professorId': row[5],
            'semester': row[6],
            'capacity': row[7],
            'enrolled': row[8],
            'status': row[9]
        }

    @staticmethod
    def list_courses(semester: str = None, limit: int = 100, offset: int = 0) -> list:
        """List courses with optional filtering"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        if semester:
            cursor.execute(
                'SELECT * FROM courses WHERE semester = ? ORDER BY code LIMIT ? OFFSET ?',
                (semester, limit, offset)
            )
        else:
            cursor.execute(
                'SELECT * FROM courses ORDER BY code LIMIT ? OFFSET ?',
                (limit, offset)
            )

        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'id': row[0],
                'code': row[1],
                'title': row[2],
                'description': row[3],
                'credits': row[4],
                'professorId': row[5],
                'semester': row[6],
                'capacity': row[7],
                'enrolled': row[8],
                'status': row[9]
            }
            for row in rows
        ]

    @staticmethod
    def update_course(course_id: int, **kwargs) -> dict:
        """Update course information"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        updates = []
        values = []

        for key, value in kwargs.items():
            if key in ['code', 'title', 'description', 'credits', 'semester', 'capacity', 'professor_id', 'status']:
                updates.append(f'{key} = ?')
                values.append(value)

        if not updates:
            conn.close()
            return CourseDB.get_course(course_id)

        values.append(course_id)

        cursor.execute(
            f"UPDATE courses SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            values
        )

        conn.commit()
        conn.close()

        logger.info(f"[COURSE SERVICE] Updated course {course_id}")
        return CourseDB.get_course(course_id)

    @staticmethod
    def assign_professor(course_id: int, professor_id: int) -> dict:
        """Assign a professor to a course"""
        return CourseDB.update_course(course_id, professor_id=professor_id)

    @staticmethod
    def update_enrollment_count(course_id: int, increment: bool = True) -> dict:
        """Update enrollment count"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT enrolled, capacity FROM courses WHERE id = ?', (course_id,))
        row = cursor.fetchone()

        if not row:
            conn.close()
            return None

        enrolled, capacity = row[0], row[1]

        if increment:
            if enrolled >= capacity:
                conn.close()
                raise ValueError("Course is at full capacity")
            new_enrolled = enrolled + 1
        else:
            new_enrolled = max(0, enrolled - 1)

        cursor.execute(
            'UPDATE courses SET enrolled = ? WHERE id = ?',
            (new_enrolled, course_id)
        )

        conn.commit()
        conn.close()

        return CourseDB.get_course(course_id)

    @staticmethod
    def add_prerequisite(course_id: int, prerequisite_course_id: int) -> dict:
        """Add a prerequisite for a course"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO course_prerequisites (course_id, prerequisite_course_id)
                VALUES (?, ?)
            ''', (course_id, prerequisite_course_id))

            conn.commit()

            logger.info(f"[COURSE SERVICE] Added prerequisite {prerequisite_course_id} to course {course_id}")

            return {
                'courseId': course_id,
                'prerequisiteCourseId': prerequisite_course_id
            }
        except sqlite3.IntegrityError:
            raise ValueError("Prerequisite already exists")
        finally:
            conn.close()

    @staticmethod
    def get_prerequisites(course_id: int) -> list:
        """Get all prerequisites for a course"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT prerequisite_course_id FROM course_prerequisites
            WHERE course_id = ?
        ''', (course_id,))

        prerequisite_ids = [row[0] for row in cursor.fetchall()]
        conn.close()

        prerequisites = []
        for prereq_id in prerequisite_ids:
            prereq = CourseDB.get_course(prereq_id)
            if prereq:
                prerequisites.append(prereq)

        return prerequisites


# REST Endpoints

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'UP',
        'service': SERVICE_NAME,
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/courses', methods=['GET'])
def list_courses():
    """List all courses"""
    try:
        semester = request.args.get('semester')
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)

        courses = CourseDB.list_courses(semester, limit, offset)

        return jsonify({
            'courses': courses,
            'count': len(courses),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses', methods=['POST'])
def create_course():
    """Create a new course"""
    try:
        data = request.get_json()

        course = CourseDB.create_course(
            code=data['code'],
            title=data['title'],
            description=data.get('description'),
            credits=data.get('credits', 3),
            semester=data.get('semester'),
            capacity=data.get('capacity', 30),
            professor_id=data.get('professorId')
        )

        return jsonify(course), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses/<int:course_id>', methods=['GET'])
def get_course(course_id: int):
    """Get a specific course"""
    try:
        course = CourseDB.get_course(course_id)

        if not course:
            return jsonify({'error': f'Course {course_id} not found'}), 404

        prerequisites = CourseDB.get_prerequisites(course_id)
        course['prerequisites'] = prerequisites

        return jsonify(course), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses/<int:course_id>', methods=['PUT'])
def update_course(course_id: int):
    """Update course information"""
    try:
        data = request.get_json()

        course = CourseDB.update_course(
            course_id,
            code=data.get('code'),
            title=data.get('title'),
            description=data.get('description'),
            credits=data.get('credits'),
            semester=data.get('semester'),
            capacity=data.get('capacity'),
            professor_id=data.get('professorId'),
            status=data.get('status')
        )

        if not course:
            return jsonify({'error': f'Course {course_id} not found'}), 404

        return jsonify(course), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses/<int:course_id>/professor/<int:professor_id>', methods=['PUT'])
def assign_professor(course_id: int, professor_id: int):
    """Assign a professor to a course"""
    try:
        course = CourseDB.assign_professor(course_id, professor_id)

        if not course:
            return jsonify({'error': f'Course {course_id} not found'}), 404

        return jsonify(course), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses/<int:course_id>/prerequisites', methods=['GET'])
def get_prerequisites(course_id: int):
    """Get prerequisites for a course"""
    try:
        prerequisites = CourseDB.get_prerequisites(course_id)

        return jsonify({
            'courseId': course_id,
            'prerequisites': prerequisites,
            'count': len(prerequisites),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses/<int:course_id>/prerequisites', methods=['POST'])
def add_prerequisite(course_id: int):
    """Add a prerequisite to a course"""
    try:
        data = request.get_json()

        result = CourseDB.add_prerequisite(course_id, data['prerequisiteCourseId'])

        return jsonify(result), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/courses/<int:course_id>/enroll', methods=['POST'])
def enroll_student(course_id: int):
    """Enroll a student in a course (update enrollment count)"""
    try:
        course = CourseDB.update_enrollment_count(course_id, increment=True)

        if not course:
            return jsonify({'error': f'Course {course_id} not found'}), 404

        return jsonify({
            'message': 'Student enrolled successfully',
            'course': course
        }), 200
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


def start_service():
    """Start the Course Service and register with registry"""

    # Initialize database
    CourseDB.init_db()

    # Register with service registry
    registry_client.register(metadata={
        'type': 'Course Management',
        'description': 'Manages courses, curricula, and course information'
    })

    print("\n" + "="*70)
    print("=" * 70)
    print("  COURSE MANAGEMENT MICROSERVICE")
    print("=" * 70)
    print(f"  Service: {SERVICE_NAME}")
    print(f"  Instance: {INSTANCE_ID}")
    print(f"  Running on: http://{SERVICE_HOST}:{SERVICE_PORT}")
    print(f"  Database: {DATABASE}")
    print("\n  Endpoints:")
    print("    - GET  /courses")
    print("    - POST /courses")
    print("    - GET  /courses/<id>")
    print("    - PUT  /courses/<id>")
    print("    - PUT  /courses/<id>/professor/<prof_id>")
    print("    - GET  /courses/<id>/prerequisites")
    print("    - POST /courses/<id>/prerequisites")
    print("    - POST /courses/<id>/enroll")
    print("=" * 70)
    print("=" * 70 + "\n")

    try:
        app.run(host=SERVICE_HOST, port=SERVICE_PORT, debug=False)
    finally:
        registry_client.deregister()


if __name__ == '__main__':
    start_service()