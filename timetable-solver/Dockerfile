# https://developers.home-assistant.io/docs/add-ons/configuration#add-on-dockerfile
ARG BUILD_FROM
FROM $BUILD_FROM

# Execute during the build of the image
ARG TEMPIO_VERSION BUILD_ARCH
RUN \
    curl -sSLf -o /usr/bin/tempio \
    "https://github.com/home-assistant/tempio/releases/download/${TEMPIO_VERSION}/tempio_${BUILD_ARCH}"

# Install Python 3, pip, and build dependencies for ortools compilation
RUN \
    apk add --no-cache \
    python3 \
    py3-pip \
    gcc \
    g++ \
    make \
    musl-dev \
    python3-dev \
    linux-headers

# Install Python dependencies
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Remove build dependencies to reduce image size
RUN \
    apk del --no-cache \
    gcc \
    g++ \
    make \
    musl-dev \
    python3-dev \
    linux-headers

# Copy root filesystem
COPY rootfs /

# Copy Python application code to /app
COPY *.py /app/
COPY config.yaml.example /app/

# Set working directory
WORKDIR /app
