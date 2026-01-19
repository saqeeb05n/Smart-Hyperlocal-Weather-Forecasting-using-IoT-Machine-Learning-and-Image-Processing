📡 Smart Hyperlocal Weather Forecasting using IoT, Machine Learning & Image Processing

A full-stack project that collects real-time environmental data using IoT sensors, uses machine learning to forecast local weather, and displays results on a web interface potentially enhanced with images or visual dashboards.
![Screenshot of Extension UI](file_2025-12-07_11.14.18.png)
🧠 Overview

This project integrates:

IoT sensor nodes (ESP32 / ESP32-CAM) to capture weather data (temperature, humidity, pressure, etc.)

Machine learning models to make short-term forecasts

Web server + UI to display live data, predictions, and graphs

Optional image processing modules (e.g., sky cameras) for visual weather checks

🟡 Note: This README is a generated template — please add your actual details and UI screenshots.

📦 Repository Structure
.
├── esp32/                   # ESP32 sensor data collection code
├── esp32cam/               # ESP32-CAM image capture code
├── models/                  # Machine learning models for forecasting
├── static/                  # Static files for web UI (CSS/JS/images)
├── app.py                   # Main web server & API
├── weather_db.sql          # Database schema with weather data tables
└── README.md               # This documentation

🧪 Features

✔️ Real-time weather data collection using IoT sensors
✔️ Local microcontroller (ESP32) uploads sensor data to server
✔️ Weather forecasting using trained ML models
✔️ Responsive web interface to display current and predicted weather
✔️ Optionally capture sky images using ESP32-CAM for visual insights
✔️ Local database to store historical data

🔧 Hardware Components
Component	Purpose
ESP32	Reads sensor data, sends to server
DHT11 / BMP280	Measures temperature, humidity, pressure
ESP32-CAM	Optional sky imagery capture
Breadboard & Wires	Connect sensors
Power Supply	For microcontroller
🚀 Setup & Installation
1. Clone the repository
git clone https://github.com/saqeeb05n/Smart-Hyperlocal-Weather-Forecasting-using-IoT-Machine-Learning-and-Image-Processing.git
cd Smart-Hyperlocal-Weather-Forecasting-using-IoT-Machine-Learning-and-Image-Processing

2. Python (Backend)

Create a virtual environment:

python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows


Install dependencies:

pip install -r requirements.txt


Start the web server:

python app.py

🌐 UI Screenshots

(Add your own screenshots here under /static/images and reference them:)

📋 Dashboard

🌦 Current Weather

📈 Forecast Graph

Replace these with your actual project UI images.

🤖 Machine Learning

The models/ folder contains trained weather forecasting models — e.g.:

LSTM time-series model for predicting temperature/humidity future values

Classifier for weather condition categories (Sunny/Rainy/Cloudy)

Pre-processing scripts for training

📊 Models are trained offline on historical data then loaded in app.py to serve forecasts.

🧪 How It Works

ESP32 reads environmental sensors

Sends data to backend using HTTP/MQTT

Backend stores it in a local SQL database

Machine learning module makes a prediction

UI displays the result along with trends

📌 Notes & Improvements

Add satellite imagery or weather radar feeds

Improve forecasting accuracy with more data

Mobile responsive UI with live updates

Alerts for severe weather conditions

🛠 Technologies Used
Layer	Tech
Backend	Python, Flask
Frontend/UI	HTML, CSS, JS
APIs	REST
ML Framework	scikit-learn, TensorFlow/Keras
Database	SQLite / SQL
IoT Firmware	Arduino / ESP32
