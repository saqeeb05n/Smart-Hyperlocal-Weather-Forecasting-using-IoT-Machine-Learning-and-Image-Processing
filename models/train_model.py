# ==============================
# HYPERLOCAL WEATHER MODEL TRAINING
# ==============================

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.preprocessing import MinMaxScaler
from sklearn.model_selection import train_test_split
import tensorflow as tf
from tensorflow.keras.models import Sequential, Model
from tensorflow.keras.layers import LSTM, Dense, Dropout, Input, GlobalAveragePooling2D
from tensorflow.keras.applications import EfficientNetB0
from tensorflow.keras.preprocessing.image import ImageDataGenerator

# ==============================
# 1. LOAD AND CLEAN SENSOR DATA
# ==============================

print("📥 Loading and cleaning sensor dataset...")

# Load data
df = pd.read_csv("bengaluru.csv")

# Convert datetime
df['date_time'] = pd.to_datetime(df['date_time'], errors='coerce')
df = df.dropna(subset=['date_time'])
df = df.sort_values('date_time')

# Select relevant columns for ESP32-like sensors
# (temperature, humidity, barometric pressure, light, rain, cloudcover)
df = df[['tempC', 'humidity', 'pressure', 'sunHour', 'precipMM', 'cloudcover']].copy()

# Rename to match sensor names
df.rename(columns={'sunHour': 'ldr', 'precipMM': 'rain'}, inplace=True)

# Convert everything to numeric (some columns may have been loaded as object)
for col in df.columns:
    df[col] = pd.to_numeric(df[col], errors='coerce')

# Drop rows with any missing values
df = df.dropna()

print("✅ Cleaned dataset shape:", df.shape)
print(df.head())

# ==============================
# 2. EXPLORATORY DATA ANALYSIS
# ==============================

plt.figure(figsize=(10, 5))
sns.heatmap(df.corr(), annot=True, cmap='coolwarm')
plt.title("Correlation Between Sensor Features")
plt.show()

df[['tempC', 'humidity', 'pressure', 'ldr']].plot(subplots=True, figsize=(12, 8), title="Feature Trends Over Time")
plt.tight_layout()
plt.show()

# ==============================
# 3. FEATURE SCALING AND SEQUENCES
# ==============================

scaler = MinMaxScaler()
scaled = scaler.fit_transform(df)

seq_len = 36  # 3-hour window for LSTM
X, y_temp, y_rain = [], [], []

for i in range(seq_len, len(scaled) - 1):
    X.append(scaled[i - seq_len:i])
    y_temp.append(df.iloc[i + 1]['tempC'])
    y_rain.append(1 if df.iloc[i + 1]['rain'] > 0 else 0)

X, y_temp, y_rain = np.array(X), np.array(y_temp), np.array(y_rain)
print("Sequence shape:", X.shape)

X_train, X_test, y_temp_train, y_temp_test = train_test_split(X, y_temp, test_size=0.2, shuffle=False)
_, _, y_rain_train, y_rain_test = train_test_split(X, y_rain, test_size=0.2, shuffle=False)

# ==============================
# 4. LSTM MODEL – TEMPERATURE PREDICTION
# ==============================

print("\n🌡️ Training LSTM for temperature prediction...")

temp_model = Sequential([
    LSTM(128, return_sequences=True, input_shape=(seq_len, X.shape[2])),
    Dropout(0.3),
    LSTM(64),
    Dense(32, activation='relu'),
    Dense(1)
])
temp_model.compile(optimizer='adam', loss='mse', metrics=['mae'])

history_temp = temp_model.fit(X_train, y_temp_train, validation_data=(X_test, y_temp_test),
                              epochs=20, batch_size=64, verbose=1)

# Plot training performance
plt.figure(figsize=(8,4))
plt.plot(history_temp.history['loss'], label='Train Loss')
plt.plot(history_temp.history['val_loss'], label='Val Loss')
plt.title("LSTM Temperature Model Loss")
plt.xlabel("Epoch")
plt.ylabel("MSE")
plt.legend()
plt.show()

temp_model.save("temp_predictor.h5")
print("✅ Temperature model saved: temp_predictor.h5")

# ==============================
# 5. LSTM MODEL – RAIN PROBABILITY
# ==============================

print("\n🌧️ Training LSTM for rain probability prediction...")

rain_model = Sequential([
    LSTM(128, return_sequences=True, input_shape=(seq_len, X.shape[2])),
    Dropout(0.3),
    LSTM(64),
    Dense(32, activation='relu'),
    Dense(1, activation='sigmoid')
])
rain_model.compile(optimizer='adam', loss='binary_crossentropy', metrics=['accuracy'])

history_rain = rain_model.fit(X_train, y_rain_train, validation_data=(X_test, y_rain_test),
                              epochs=20, batch_size=64, verbose=1)

# Plot accuracy
plt.figure(figsize=(8,4))
plt.plot(history_rain.history['accuracy'], label='Train Acc')
plt.plot(history_rain.history['val_accuracy'], label='Val Acc')
plt.title("LSTM Rain Prediction Accuracy")
plt.xlabel("Epoch")
plt.ylabel("Accuracy")
plt.legend()
plt.show()

rain_model.save("rain_predictor.h5")
print("✅ Rain probability model saved: rain_predictor.h5")

# ==============================
# 6. CLOUD IMAGE MODEL (CNN)
# ==============================

print("\n☁️ Training cloud image classifier (EfficientNetB0)...")

cloud_data_dir = "clouds_train"  # path to your dataset folder

datagen = ImageDataGenerator(
    rescale=1./255,
    rotation_range=20,
    zoom_range=0.2,
    horizontal_flip=True,
    validation_split=0.2
)

train_gen = datagen.flow_from_directory(
    cloud_data_dir,
    target_size=(224, 224),
    batch_size=16,
    subset='training',
    class_mode='categorical'
)

val_gen = datagen.flow_from_directory(
    cloud_data_dir,
    target_size=(224, 224),
    batch_size=16,
    subset='validation',
    class_mode='categorical'
)

# Base CNN model
base_model = EfficientNetB0(weights='imagenet', include_top=False, input_shape=(224,224,3))
x = GlobalAveragePooling2D()(base_model.output)
x = Dense(256, activation='relu')(x)
x = Dropout(0.4)(x)
output = Dense(7, activation='softmax')(x)

cnn_model = Model(inputs=base_model.input, outputs=output)
cnn_model.compile(optimizer='adam', loss='categorical_crossentropy', metrics=['accuracy'])

history_cnn = cnn_model.fit(train_gen, validation_data=val_gen, epochs=15, verbose=1)

# Plot CNN accuracy
plt.figure(figsize=(8,4))
plt.plot(history_cnn.history['accuracy'], label='Train Acc')
plt.plot(history_cnn.history['val_accuracy'], label='Val Acc')
plt.title("CNN Cloud Classifier Accuracy")
plt.xlabel("Epoch")
plt.ylabel("Accuracy")
plt.legend()
plt.show()

cnn_model.save("cloud_classifier.h5")
print("✅ Cloud classifier model saved: cloud_classifier.h5")

# ==============================
# 7. SUMMARY
# ==============================

print("\n🎉 All models trained and saved successfully!")
print(" - temp_predictor.h5 (Temperature forecast)")
print(" - rain_predictor.h5 (Rain probability forecast)")
print(" - cloud_classifier.h5 (Cloud image classifier)")
