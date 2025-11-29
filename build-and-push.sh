#!/bin/bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}Building and pushing Timetable Solver Docker images to GHCR${NC}"

# Change to the timetable-solver directory
cd "$(dirname "$0")/timetable-solver"

# Set variables
REGISTRY="ghcr.io"
USERNAME="coernel82"
GITHUB_TOKEN="${1}"

# Read VERSION from config.yaml
VERSION=$(grep "^version:" config.yaml | sed 's/.*: "\(.*\)"/\1/')

# Check if token was provided
if [ -z "$GITHUB_TOKEN" ]; then
    echo -e "${RED}ERROR: GitHub token not provided!${NC}"
    echo "Usage: ./build-and-push.sh YOUR_GITHUB_TOKEN"
    exit 1
fi

echo ""
echo -e "${BLUE}===== STEP 1: Login to GHCR =====${NC}"
echo "$GITHUB_TOKEN" | docker login "$REGISTRY" -u "$USERNAME" --password-stdin
if [ $? -ne 0 ]; then
    echo -e "${RED}ERROR: Failed to login to GHCR${NC}"
    exit 1
fi

echo ""
echo -e "${BLUE}===== STEP 2: Build aarch64 image (for Raspberry Pi 5) =====${NC}"
echo "Building $REGISTRY/$USERNAME/aarch64-addon-timetable-solver:$VERSION"
docker buildx build --push \
  -t "$REGISTRY/$USERNAME/aarch64-addon-timetable-solver:$VERSION" \
  -t "$REGISTRY/$USERNAME/aarch64-addon-timetable-solver:latest" \
  --build-arg BUILD_FROM=ghcr.io/home-assistant/aarch64-base-debian:latest \
  --build-arg TEMPIO_VERSION=2021.09.0 \
  --build-arg BUILD_ARCH=aarch64 \
  --platform linux/arm64 .

if [ $? -ne 0 ]; then
    echo -e "${RED}ERROR: Failed to build aarch64 image${NC}"
    echo "Note: This requires Docker buildx. Make sure Docker Desktop is running."
    exit 1
fi

echo ""
echo -e "${GREEN}===== SUCCESS! =====${NC}"
echo -e "${GREEN}aarch64 image built and pushed to GHCR!${NC}"
echo ""
echo "Image available at:"
echo -e "${BLUE}  - $REGISTRY/$USERNAME/aarch64-addon-timetable-solver:$VERSION${NC}"
echo -e "${BLUE}  - $REGISTRY/$USERNAME/aarch64-addon-timetable-solver:latest${NC}"
echo ""
echo "The image is now ready for your Raspberry Pi 5!"
echo "You can now reinstall the addon in Home Assistant."
echo ""
