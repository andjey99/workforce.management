#!/bin/bash

echo "Starting setup..."
echo "You will be prompted for your sudo password to install python3-venv and python3-pip."
sudo apt-get update && sudo apt-get install -y python3-venv python3-pip

echo "Setting up Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

echo "Installing required Python dependencies..."
pip install streamlit pandas pulp plotly xlsxwriter

echo "Starting the Streamlit application..."
streamlit run app.py
