# ---------------------------------------
# Base Image (Lightweight)
# ---------------------------------------
FROM python:3.11-slim

# ---------------------------------------
# Environment Variables
# ---------------------------------------
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

# ---------------------------------------
# Install System Dependencies
# Required for numpy, pandas, xgboost
# ---------------------------------------
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------
# Set Working Directory
# ---------------------------------------
WORKDIR /app

# ---------------------------------------
# Install Python Dependencies (Layer caching)
# ---------------------------------------
COPY requirements.txt .

RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ---------------------------------------
# Copy Application Code
# ---------------------------------------
COPY . .

# ---------------------------------------
# Ensure ML model exists
# ---------------------------------------
# (Optional but recommended check)
RUN test -f ml/fraud_model.pkl || echo " Model file missing!"

# ---------------------------------------
# Expose Port (Cloud Run uses 8080)
# ---------------------------------------
EXPOSE 8080

# ---------------------------------------
# Run Application (Production)
# ---------------------------------------
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--threads", "4", "--timeout", "120", "app:app"]