# Use an official Python runtime as a parent image
FROM python:3.10-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# Set the working directory in the container
WORKDIR /app

# Copy the entire project to the container
COPY . /app/

# Install the main Python dependencies for the unified_platform
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r unified_platform/requirements.txt

# Maintain the default port logic of server.py (which binds to PLATFORM_BIND_PORT or 8090 by default)
EXPOSE 8090

# Change working directory to where the server file is located
WORKDIR /app/unified_platform

# Run the server
CMD ["python", "server.py"]
