FROM ubuntu:22.04

# Set environment variables
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

# Update system packages
RUN apt-get update && apt-get install -y \
    build-essential \
    gcc \
    git \
    python3 \
    python3-pip \
    sudo \
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create app directory
WORKDIR /app

# Copy the entire L1TF project
COPY . /app/

# Install Python dependencies
RUN pip3 install --no-cache-dir -r api_server/requirements.txt

# Compile the PoC
RUN cd /app && \
    if [ -f build.sh ]; then SKIP_KMOD_BUILD=1 bash build.sh; fi

# Expose the service port
EXPOSE 3030

# Set working directory to api_server
WORKDIR /app/api_server

# Run the service
CMD ["python3", "main.py", "--host", "0.0.0.0", "--port", "3030"]
