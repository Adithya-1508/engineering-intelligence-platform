# ==============================================================================
# Stage 1: Build virtual environment and compile dependencies
# ==============================================================================
FROM python:3.11-slim AS builder

# Set workspace directory
WORKDIR /build

# Install system dependencies needed for compiling binary dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Create and isolate virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy python dependencies file
COPY requirements.txt .

# Install and build dependency modules
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt


# ==============================================================================
# Stage 2: Minimal runner stage
# ==============================================================================
FROM python:3.11-slim AS runner

WORKDIR /app

# Install runtime libraries (git for VCS integration, libpq for PostgreSQL connectivity)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy pre-compiled dependencies and virtual environment
COPY --from=builder /opt/venv /opt/venv

# Configure environmental path variables
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Create a non-privileged user and group for application execution isolation (UID/GID 10001)
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -m -s /bin/bash appuser

# Copy application source code and adjust ownership
COPY --chown=appuser:appgroup . .

# Switch running process context to the non-privileged user
USER appuser

# Expose standard FastAPI backend port
EXPOSE 8000

# Executable launch command (runs FastAPI through Uvicorn)
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
