"""
Professor Management Microservice - Enhanced with Service Discovery
Database: SQLite
Port: 5002

Responsible for managing faculty member data and course assignments.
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
SERVICE_NAME = 'professor-service'
INSTANCE_ID = 'professor-service-instance-1'
SERVICE_HOST = 'localhost'
SERVICE_PORT = 5002
DATABASE = 'professors.db'

# Initialize registry client
registry_client = RegistryClient(
    service_name=SERVICE_NAME,
    instance_id=INSTANCE_ID,
    host=SERVICE_HOST,
    port=SERVICE_PORT
)


class ProfessorDB:
    """Database operations for professors"""

    @staticmethod
    def init_db():
        """Initialize database schema"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS professors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                specialization TEXT,
                department TEXT,
                phone TEXT,
                office_location TEXT,
                hire_date TEXT,
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS professor_courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                professor_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                assignment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (professor_id) REFERENCES professors(id)
            )
        ''')

        conn.commit()
        conn.close()

    @staticmethod
    def create_professor(email: str, first_name: str, last_name: str,
                        specialization: str = None, department: str = None,
                        phone: str = None, office_location: str = None,
                        hire_date: str = None) -> dict:
        """Create a new professor"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO professors (email, first_name, last_name, specialization, department, phone, office_location, hire_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (email, first_name, last_name, specialization, department, phone, office_location, hire_date))

            conn.commit()
            professor_id = cursor.lastrowid

            logger.info(f"[PROFESSOR SERVICE] Created professor {professor_id}: {email}")

            return {
                'id': professor_id,
                'email': email,
                'firstName': first_name,
                'lastName': last_name,
                'specialization': specialization,
                'department': department,
                'phone': phone,
                'officeLocation': office_location,
                'hireDate': hire_date,
                'status': 'ACTIVE'
            }
        except sqlite3.IntegrityError:
            raise ValueError(f"Professor with email {email} already exists")
        finally:
            conn.close()

    @staticmethod
    def get_professor(professor_id: int) -> dict:
        """Get a specific professor"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM professors WHERE id = ?', (professor_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return {
            'id': row[0],
            'email': row[1],
            'firstName': row[2],
            'lastName': row[3],
            'specialization': row[4],
            'department': row[5],
            'phone': row[6],
            'officeLocation': row[7],
            'hireDate': row[8],
            'status': row[9]
        }

    @staticmethod
    def list_professors(department: str = None, limit: int = 100, offset: int = 0) -> list:
        """List professors with optional filtering"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        if department:
            cursor.execute(
                'SELECT * FROM professors WHERE department = ? ORDER BY last_name LIMIT ? OFFSET ?',
                (department, limit, offset)
            )
        else:
            cursor.execute(
                'SELECT * FROM professors ORDER BY last_name LIMIT ? OFFSET ?',
                (limit, offset)
            )

        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'id': row[0],
                'email': row[1],
                'firstName': row[2],
                'lastName': row[3],
                'specialization': row[4],
                'department': row[5],
                'phone': row[6],
                'officeLocation': row[7],
                'hireDate': row[8],
                'status': row[9]
            }
            for row in rows
        ]

    @staticmethod
    def update_professor(professor_id: int, **kwargs) -> dict:
        """Update professor information"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        updates = []
        values = []

        for key, value in kwargs.items():
            if key in ['email', 'first_name', 'last_name', 'specialization', 'department', 'phone', 'office_location', 'status']:
                updates.append(f'{key} = ?')
                values.append(value)

        if not updates:
            conn.close()
            return ProfessorDB.get_professor(professor_id)

        values.append(professor_id)

        cursor.execute(
            f"UPDATE professors SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            values
        )

        conn.commit()
        conn.close()

        logger.info(f"[PROFESSOR SERVICE] Updated professor {professor_id}")
        return ProfessorDB.get_professor(professor_id)

    @staticmethod
    def assign_course(professor_id: int, course_id: int) -> dict:
        """Assign a course to a professor"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO professor_courses (professor_id, course_id)
                VALUES (?, ?)
            ''', (professor_id, course_id))

            conn.commit()
            assignment_id = cursor.lastrowid

            logger.info(f"[PROFESSOR SERVICE] Assigned course {course_id} to professor {professor_id}")

            return {
                'assignmentId': assignment_id,
                'professorId': professor_id,
                'courseId': course_id,
                'status': 'ACTIVE'
            }
        except sqlite3.IntegrityError:
            raise ValueError(f"Professor {professor_id} is already assigned to course {course_id}")
        finally:
            conn.close()

    @staticmethod
    def get_professor_courses(professor_id: int) -> list:
        """Get all courses assigned to a professor"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT id, course_id, assignment_date, status FROM professor_courses
            WHERE professor_id = ?
            ORDER BY assignment_date DESC
        ''', (professor_id,))

        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'assignmentId': row[0],
                'professorId': professor_id,
                'courseId': row[1],
                'assignmentDate': row[2],
                'status': row[3]
            }
            for row in rows
        ]

    @staticmethod
    def unassign_course(professor_id: int, course_id: int) -> bool:
        """Remove a course assignment"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            DELETE FROM professor_courses
            WHERE professor_id = ? AND course_id = ?
        ''', (professor_id, course_id))

        conn.commit()
        success = cursor.rowcount > 0
        conn.close()

        if success:
            logger.info(f"[PROFESSOR SERVICE] Unassigned course {course_id} from professor {professor_id}")

        return success


# REST Endpoints

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'UP',
        'service': SERVICE_NAME,
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/professors', methods=['GET'])
def list_professors():
    """List all professors"""
    try:
        department = request.args.get('department')
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)

        professors = ProfessorDB.list_professors(department, limit, offset)

        return jsonify({
            'professors': professors,
            'count': len(professors),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/professors', methods=['POST'])
def create_professor():
    """Create a new professor"""
    try:
        data = request.get_json()

        professor = ProfessorDB.create_professor(
            email=data['email'],
            first_name=data['firstName'],
            last_name=data['lastName'],
            specialization=data.get('specialization'),
            department=data.get('department'),
            phone=data.get('phone'),
            office_location=data.get('officeLocation'),
            hire_date=data.get('hireDate')
        )

        return jsonify(professor), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/professors/<int:professor_id>', methods=['GET'])
def get_professor(professor_id: int):
    """Get a specific professor"""
    try:
        professor = ProfessorDB.get_professor(professor_id)

        if not professor:
            return jsonify({'error': f'Professor {professor_id} not found'}), 404

        courses = ProfessorDB.get_professor_courses(professor_id)
        professor['assignedCourses'] = courses

        return jsonify(professor), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/professors/<int:professor_id>', methods=['PUT'])
def update_professor(professor_id: int):
    """Update professor information"""
    try:
        data = request.get_json()

        professor = ProfessorDB.update_professor(
            professor_id,
            email=data.get('email'),
            first_name=data.get('firstName'),
            last_name=data.get('lastName'),
            specialization=data.get('specialization'),
            department=data.get('department'),
            phone=data.get('phone'),
            office_location=data.get('officeLocation')
        )

        if not professor:
            return jsonify({'error': f'Professor {professor_id} not found'}), 404

        return jsonify(professor), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/professors/<int:professor_id>/courses', methods=['GET'])
def get_professor_courses(professor_id: int):
    """Get all courses assigned to a professor"""
    try:
        courses = ProfessorDB.get_professor_courses(professor_id)

        return jsonify({
            'professorId': professor_id,
            'assignedCourses': courses,
            'count': len(courses),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/professors/<int:professor_id>/courses', methods=['POST'])
def assign_course(professor_id: int):
    """Assign a course to a professor"""
    try:
        data = request.get_json()

        assignment = ProfessorDB.assign_course(professor_id, data['courseId'])

        return jsonify(assignment), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/professors/<int:professor_id>/courses/<int:course_id>', methods=['DELETE'])
def unassign_course(professor_id: int, course_id: int):
    """Remove a course assignment"""
    try:
        success = ProfessorDB.unassign_course(professor_id, course_id)

        if not success:
            return jsonify({'error': 'Course assignment not found'}), 404

        return jsonify({
            'message': 'Course assignment removed',
            'professorId': professor_id,
            'courseId': course_id
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


def start_service():
    """Start the Professor Service and register with registry"""

    # Initialize database
    ProfessorDB.init_db()

    # Register with service registry
    registry_client.register(metadata={
        'type': 'Professor Management',
        'description': 'Manages faculty members and course assignments'
    })

    print("\n" + "="*70)
    print("=" * 70)
    print("  PROFESSOR MANAGEMENT MICROSERVICE")
    print("=" * 70)
    print(f"  Service: {SERVICE_NAME}")
    print(f"  Instance: {INSTANCE_ID}")
    print(f"  Running on: http://{SERVICE_HOST}:{SERVICE_PORT}")
    print(f"  Database: {DATABASE}")
    print("\n  Endpoints:")
    print("    - GET  /professors")
    print("    - POST /professors")
    print("    - GET  /professors/<id>")
    print("    - PUT  /professors/<id>")
    print("    - GET  /professors/<id>/courses")
    print("    - POST /professors/<id>/courses")
    print("    - DELETE /professors/<id>/courses/<course_id>")
    print("=" * 70)
    print("=" * 70 + "\n")

    try:
        app.run(host=SERVICE_HOST, port=SERVICE_PORT, debug=False)
    finally:
        registry_client.deregister()


if __name__ == '__main__':
    start_service()