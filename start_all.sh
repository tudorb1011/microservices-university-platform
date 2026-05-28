#!/bin/bash

# University Microservices - Complete System Startup
# Modified for folder structure: services in subfolders

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration - UPDATED FOR FOLDER STRUCTURE
SERVICES=(
    "api_gateway.py:API Gateway:8000"
    "student_service/student_service_app.py:Student Service:5001"
    "professor_service/professor_service_app.py:Professor Service:5002"
    "course_service/course_service_app.py:Course Service:5003"
    "grading_service/grading_service_app.py:Grading Service:5004"
)

# Check Python is installed
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}Python 3 is not installed${NC}"
    exit 1
fi

# Check required packages
echo -e "${BLUE}Checking dependencies...${NC}"
python3 -c "import flask" 2>/dev/null
if [ $? -ne 0 ]; then
    echo -e "${YELLOW}Installing Flask...${NC}"
    pip install flask
fi

python3 -c "import requests" 2>/dev/null
if [ $? -ne 0 ]; then
    echo -e "${YELLOW}Installing requests...${NC}"
    pip install requests
fi

# Function to check if port is available
check_port() {
    local port=$1
    if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
        return 1  # Port is in use
    else
        return 0  # Port is available
    fi
}

# Function to start a service
start_service() {
    local service_file=$1
    local service_name=$2
    local port=$3

    # Check if port is available
    if ! check_port $port; then
        echo -e "${RED}✗ Port $port is already in use for $service_name${NC}"
        return 1
    fi

    # Check if file exists
    if [ ! -f "$service_file" ]; then
        echo -e "${RED}✗ File not found: $service_file${NC}"
        return 1
    fi

    # Create a new terminal/process for the service
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        osascript -e "tell app \"Terminal\" to do script \"cd '$PWD' && python3 $service_file\""
        echo -e "${GREEN}✓ Started $service_name (Port $port)${NC}"
    elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
        # Linux - using screen or gnome-terminal
        if command -v screen &> /dev/null; then
            screen -d -m -S "service_${port}" python3 "$service_file"
            echo -e "${GREEN}✓ Started $service_name (Port $port) in screen session${NC}"
        elif command -v gnome-terminal &> /dev/null; then
            gnome-terminal -- bash -c "cd '$PWD' && python3 $service_file"
            echo -e "${GREEN}✓ Started $service_name (Port $port)${NC}"
        else
            # Fallback: run in background
            nohup python3 "$service_file" > service_${port}.log 2>&1 &
            echo -e "${GREEN}✓ Started $service_name (Port $port) in background${NC}"
        fi
    else
        # Windows
        start cmd.exe /k python3 "$service_file"
        echo -e "${GREEN}✓ Started $service_name (Port $port)${NC}"
    fi

    sleep 2  # Give service time to start
}

# Clear screen
clear

# Print header
echo -e "${BLUE}"
echo "╔════════════════════════════════════════════════════════════════════════╗"
echo "║          University Microservices - System Startup                     ║"
echo "║                                                                        ║"
echo "║  Components:                                                           ║"
echo "║    • API Gateway (Port 5000)                                           ║"
echo "║    • Student Service (Port 5001)                                       ║"
echo "║    • Professor Service (Port 5002)                                     ║"
echo "║    • Course Service (Port 5003)                                        ║"
echo "║    • Grading Service (Port 5004)                                       ║"
echo "╚════════════════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

# Check all ports before starting
echo -e "${YELLOW}Checking ports...${NC}"
all_ports_available=true

for service in "${SERVICES[@]}"; do
    IFS=':' read -r file name port <<< "$service"
    if ! check_port $port; then
        echo -e "${RED}  ✗ Port $port is in use${NC}"
        all_ports_available=false
    else
        echo -e "${GREEN}  ✓ Port $port is available${NC}"
    fi
done

if [ "$all_ports_available" = false ]; then
    echo -e "${RED}Cannot start services - some ports are in use${NC}"
    echo "Use 'lsof -i :PORT' to find which process is using the port"
    exit 1
fi

# Start services
echo -e "\n${BLUE}Starting services in order...${NC}\n"

for service in "${SERVICES[@]}"; do
    IFS=':' read -r file name port <<< "$service"
    start_service "$file" "$name" "$port"
done

# Wait a bit for services to fully start
echo -e "\n${YELLOW}Waiting for services to fully start (15 seconds)...${NC}"
sleep 15

# Check gateway health
echo -e "\n${BLUE}Checking system health...${NC}"

health_check() {
    local url=$1
    local name=$2

    if curl -s "$url" > /dev/null 2>&1; then
        echo -e "${GREEN}✓ $name is responding${NC}"
        return 0
    else
        echo -e "${RED}✗ $name is not responding${NC}"
        return 1
    fi
}

health_check "http://localhost:5000/health" "API Gateway"
health_check "http://localhost:5001/health" "Student Service"
health_check "http://localhost:5002/health" "Professor Service"
health_check "http://localhost:5003/health" "Course Service"
health_check "http://localhost:5004/health" "Grading Service"

# Check service discovery
echo -e "\n${BLUE}Checking service discovery...${NC}"
discovered=$(curl -s http://localhost:5000/registry/services 2>/dev/null | grep -o '"services"' | head -c 100)
if [ ! -z "$discovered" ]; then
    echo -e "${GREEN}✓ Service registry operational${NC}"
    echo "  Discovered services available at: http://localhost:5000/registry/services"
else
    echo -e "${YELLOW}⚠ Service registry not yet populated${NC}"
fi

# Print next steps
echo -e "\n${GREEN}═══════════════════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}All services started successfully!${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════════════════════════${NC}\n"

echo -e "${BLUE}Quick Links:${NC}"
echo "  Gateway Health:        http://localhost:5000/health"
echo "  Gateway Info:          http://localhost:5000/gateway-info"
echo "  Service Registry:      http://localhost:5000/registry"
echo "  Circuit Breakers:      http://localhost:5000/circuit-breakers"
echo ""

echo -e "${BLUE}Test Commands:${NC}"
echo "  curl http://localhost:5000/health"
echo "  curl http://localhost:5000/registry/services"
echo "  curl http://localhost:5000/circuit-breakers"
echo ""

echo -e "${BLUE}Student Service API:${NC}"
echo "  Create Student:        POST http://localhost:5000/students"
echo "  Get Student:           GET http://localhost:5000/students/<id>"
echo "  Get Student Grades:    GET http://localhost:5000/students/<id>/grades"
echo ""

echo -e "${BLUE}Course Service API:${NC}"
echo "  Create Course:         POST http://localhost:5000/courses"
echo "  Get Course:            GET http://localhost:5000/courses/<id>"
echo ""

echo -e "${BLUE}Professor Service API:${NC}"
echo "  Create Professor:      POST http://localhost:5000/professors"
echo "  Get Professor:         GET http://localhost:5000/professors/<id>"
echo ""

echo -e "${BLUE}Grading Service API:${NC}"
echo "  Add Grade:             POST http://localhost:5000/grades"
echo "  Get Student Grades:    GET http://localhost:5000/grades/student/<id>"
echo ""

echo -e "${YELLOW}To run integration tests:${NC}"
echo "  python3 test_integration.py"
echo ""

echo -e "${YELLOW}To stop all services:${NC}"
echo "  Press Ctrl+C in each terminal"
echo ""

echo -e "${BLUE}System is ready for testing!${NC}\n"