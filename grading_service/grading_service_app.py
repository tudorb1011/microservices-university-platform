"""
Grading Service Microservice - Enhanced with Service Discovery
Database: SQLite
Port: 5004

Responsible for managing grades and academic records.
Integrates with Service Registry for dynamic discovery.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, request, jsonify
import sqlite3
from datetime import datetime
import logging
import requests

from service_registry import RegistryClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Service configuration
SERVICE_NAME = 'grading-service'
INSTANCE_ID = 'grading-service-instance-1'
SERVICE_HOST = 'localhost'
SERVICE_PORT = 5004
DATABASE = 'grades.db'

# Initialize registry client
registry_client = RegistryClient(
    service_name=SERVICE_NAME,
    instance_id=INSTANCE_ID,
    host=SERVICE_HOST,
    port=SERVICE_PORT
)


class GradingDB:
    """Database operations for grades"""

    @staticmethod
    def init_db():
        """Initialize database schema"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS grades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                score REAL NOT NULL,
                grade_letter TEXT,
                submission_date TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS grade_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grade_id INTEGER NOT NULL,
                old_score REAL,
                new_score REAL,
                changed_by TEXT,
                change_date TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (grade_id) REFERENCES grades(id)
            )
        ''')

        conn.commit()
        conn.close()

    @staticmethod
    def _calculate_letter_grade(score: float) -> str:
        """Convert numeric score to letter grade"""
        if score >= 90:
            return 'A'
        elif score >= 80:
            return 'B'
        elif score >= 70:
            return 'C'
        elif score >= 60:
            return 'D'
        else:
            return 'F'

    @staticmethod
    def add_grade(student_id: int, course_id: int, score: float, submission_date: str = None) -> dict:
        """Add a grade for a student"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        if not (0 <= score <= 100):
            raise ValueError("Score must be between 0 and 100")

        grade_letter = GradingDB._calculate_letter_grade(score)

        try:
            cursor.execute('''
                INSERT INTO grades (student_id, course_id, score, grade_letter, submission_date)
                VALUES (?, ?, ?, ?, ?)
            ''', (student_id, course_id, score, grade_letter, submission_date))

            conn.commit()
            grade_id = cursor.lastrowid

            logger.info(f"[GRADING SERVICE] Added grade {grade_id}: student={student_id}, course={course_id}, score={score}")

            return {
                'id': grade_id,
                'studentId': student_id,
                'courseId': course_id,
                'score': score,
                'letter': grade_letter,
                'submissionDate': submission_date
            }
        finally:
            conn.close()

    @staticmethod
    def get_grade(grade_id: int) -> dict:
        """Get a specific grade"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM grades WHERE id = ?', (grade_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return {
            'id': row[0],
            'studentId': row[1],
            'courseId': row[2],
            'score': row[3],
            'letter': row[4],
            'submissionDate': row[5],
            'createdAt': row[6]
        }

    @staticmethod
    def get_student_grades(student_id: int) -> list:
        """Get all grades for a student"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM grades WHERE student_id = ? ORDER BY course_id', (student_id,))
        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'id': row[0],
                'studentId': row[1],
                'courseId': row[2],
                'score': row[3],
                'letter': row[4],
                'submissionDate': row[5]
            }
            for row in rows
        ]

    @staticmethod
    def get_course_grades(course_id: int) -> list:
        """Get all grades for a course"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM grades WHERE course_id = ? ORDER BY student_id', (course_id,))
        rows = cursor.fetchall()
        conn.close()

        return [
            {
                'id': row[0],
                'studentId': row[1],
                'courseId': row[2],
                'score': row[3],
                'letter': row[4]
            }
            for row in rows
        ]

    @staticmethod
    def update_grade(grade_id: int, score: float) -> dict:
        """Update a grade"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        if not (0 <= score <= 100):
            raise ValueError("Score must be between 0 and 100")

        # Get old grade
        cursor.execute('SELECT * FROM grades WHERE id = ?', (grade_id,))
        row = cursor.fetchone()

        if not row:
            conn.close()
            return None

        old_score = row[3]
        grade_letter = GradingDB._calculate_letter_grade(score)

        try:
            cursor.execute('''
                UPDATE grades SET score = ?, grade_letter = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (score, grade_letter, grade_id))

            # Record history
            cursor.execute('''
                INSERT INTO grade_history (grade_id, old_score, new_score, change_date)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ''', (grade_id, old_score, score))

            conn.commit()
            logger.info(f"[GRADING SERVICE] Updated grade {grade_id}: {old_score} -> {score}")

            return {
                'id': grade_id,
                'studentId': row[1],
                'courseId': row[2],
                'score': score,
                'letter': grade_letter
            }
        finally:
            conn.close()

    @staticmethod
    def get_statistics(course_id: int = None, student_id: int = None) -> dict:
        """Get grade statistics"""
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        query = 'SELECT score FROM grades WHERE 1=1'
        params = []

        if course_id:
            query += ' AND course_id = ?'
            params.append(course_id)

        if student_id:
            query += ' AND student_id = ?'
            params.append(student_id)

        cursor.execute(query, params)
        scores = [row[0] for row in cursor.fetchall()]
        conn.close()

        if not scores:
            return {
                'count': 0,
                'average': 0,
                'min': 0,
                'max': 0
            }

        return {
            'count': len(scores),
            'average': round(sum(scores) / len(scores), 2),
            'min': min(scores),
            'max': max(scores)
        }


# REST Endpoints

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'UP',
        'service': SERVICE_NAME,
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/grades', methods=['POST'])
def add_grade():
    """Add a new grade"""
    try:
        data = request.get_json()

        grade = GradingDB.add_grade(
            student_id=data['studentId'],
            course_id=data['courseId'],
            score=data['score'],
            submission_date=data.get('submissionDate')
        )

        return jsonify(grade), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/grades/<int:grade_id>', methods=['GET'])
def get_grade(grade_id: int):
    """Get a specific grade"""
    try:
        grade = GradingDB.get_grade(grade_id)

        if not grade:
            return jsonify({'error': f'Grade {grade_id} not found'}), 404

        return jsonify(grade), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/grades/<int:grade_id>', methods=['PUT'])
def update_grade(grade_id: int):
    """Update a grade"""
    try:
        data = request.get_json()

        grade = GradingDB.update_grade(grade_id, data['score'])

        if not grade:
            return jsonify({'error': f'Grade {grade_id} not found'}), 404

        return jsonify(grade), 200
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except KeyError as e:
        return jsonify({'error': f'Missing field: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/grades/student/<int:student_id>', methods=['GET'])
def get_student_grades(student_id: int):
    """Get all grades for a student"""
    try:
        grades = GradingDB.get_student_grades(student_id)

        return jsonify({
            'studentId': student_id,
            'grades': grades,
            'count': len(grades),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/grades/course/<int:course_id>', methods=['GET'])
def get_course_grades(course_id: int):
    """Get all grades for a course"""
    try:
        grades = GradingDB.get_course_grades(course_id)

        return jsonify({
            'courseId': course_id,
            'grades': grades,
            'count': len(grades),
            'statistics': GradingDB.get_statistics(course_id=course_id),
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/statistics/course/<int:course_id>', methods=['GET'])
def get_course_statistics(course_id: int):
    """Get grade statistics for a course"""
    try:
        stats = GradingDB.get_statistics(course_id=course_id)

        return jsonify({
            'courseId': course_id,
            'statistics': stats,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/statistics/student/<int:student_id>', methods=['GET'])
def get_student_statistics(student_id: int):
    """Get grade statistics for a student"""
    try:
        stats = GradingDB.get_statistics(student_id=student_id)

        return jsonify({
            'studentId': student_id,
            'statistics': stats,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"[ERROR] {str(e)}")
        return jsonify({'error': str(e)}), 500


def start_service():
    """Start the Grading Service and register with registry"""

    # Initialize database
    GradingDB.init_db()

    # Register with service registry
    registry_client.register(metadata={
        'type': 'Grading Management',
        'description': 'Manages student grades and academic records'
    })

    print("\n" + "="*70)
    print("=" * 70)
    print("  GRADING SERVICE MICROSERVICE")
    print("=" * 70)
    print(f"  Service: {SERVICE_NAME}")
    print(f"  Instance: {INSTANCE_ID}")
    print(f"  Running on: http://{SERVICE_HOST}:{SERVICE_PORT}")
    print(f"  Database: {DATABASE}")
    print("\n  Endpoints:")
    print("    - POST /grades")
    print("    - GET  /grades/<id>")
    print("    - PUT  /grades/<id>")
    print("    - GET  /grades/student/<student_id>")
    print("    - GET  /grades/course/<course_id>")
    print("    - GET  /statistics/course/<course_id>")
    print("    - GET  /statistics/student/<student_id>")
    print("=" * 70)
    print("=" * 70 + "\n")

    try:
        app.run(host=SERVICE_HOST, port=SERVICE_PORT, debug=False)
    finally:
        registry_client.deregister()


if __name__ == '__main__':
    start_service()