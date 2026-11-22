# ==============================================================================
# Software Intelligence Platform (SIP) - Production Frontend Dockerfile
# Multi-stage: Node build -> Nginx Alpine static serving + reverse proxy
# ==============================================================================

FROM node:22-alpine AS builder

WORKDIR /app

# Enable corepack for pnpm
RUN corepack enable && corepack prepare pnpm@latest --activate

# Cache package dependencies
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# Copy UI source code and build production assets
COPY . .
RUN pnpm build

# ==============================================================================
# Runtime Stage: High-performance Nginx Alpine
# ==============================================================================
FROM nginx:1.27-alpine AS runtime

# Remove default nginx configurations
RUN rm -rf /etc/nginx/conf.d/* /usr/share/nginx/html/*

# Copy custom Nginx configuration with SPA fallback and API proxy
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy compiled assets from builder
COPY --from=builder /app/dist /usr/share/nginx/html

# Expose HTTP port
EXPOSE 80

# Run nginx in foreground
CMD ["nginx", "-g", "daemon off;"]
