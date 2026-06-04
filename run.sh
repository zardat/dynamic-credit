#!/bin/bash
# Run the GeoSmart Credit Enablement app

echo "Starting GeoSmart Credit Enablement server..."
echo "Server will be available at http://localhost:8030"
echo "Press Ctrl+C to stop the server"
echo ""

python -m uvicorn main:app --host 0.0.0.0 --port 8030 --reload

