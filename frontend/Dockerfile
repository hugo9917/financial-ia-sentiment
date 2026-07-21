# Stage 1: Dependencies
FROM node:18 as dependencies

# Set working directory
WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm ci --only=production && npm cache clean --force

# Stage 2: Development dependencies
FROM node:18 as dev-dependencies

# Set working directory
WORKDIR /app

# Copy package files
COPY package*.json ./

# Install all dependencies (including dev dependencies)
RUN npm ci && npm cache clean --force

# Stage 3: Build stage
FROM dev-dependencies as build

# Copy source code
COPY . .

# Set build environment
ENV NODE_ENV=production \
    VITE_API_URL=http://localhost:8000

# Build the application
ENV NODE_OPTIONS="--max-old-space-size=4096"
RUN npm run build

# Stage 4: Production image
FROM nginx:alpine as production

# Install curl for health checks
RUN apk add --no-cache curl

# Copy nginx configuration
COPY nginx.conf /etc/nginx/nginx.conf

# Copy built application
COPY --from=build /app/dist /usr/share/nginx/html

# Create nginx user if it doesn't exist (handle existing user/group)
RUN addgroup -g 1001 -S nginx 2>/dev/null || true && \
    adduser -S -D -H -u 1001 -h /var/cache/nginx -s /sbin/nologin -G nginx -g nginx nginx 2>/dev/null || true

# Set proper permissions
RUN chown -R nginx:nginx /usr/share/nginx/html && \
    chown -R nginx:nginx /var/cache/nginx && \
    chown -R nginx:nginx /var/log/nginx && \
    chown -R nginx:nginx /etc/nginx/conf.d

# Switch to non-root user
# USER nginx

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:80 || exit 1

# Expose port
EXPOSE 80

# Start nginx
CMD ["nginx", "-g", "daemon off;"]

# Stage 5: Development image
FROM dev-dependencies as development

# Set working directory
WORKDIR /app

# Copy source code
COPY . .

# Set development environment
ENV NODE_ENV=development \
    VITE_API_URL=http://localhost:8000

# Expose port
EXPOSE 5173

# Start development server
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# Stage 6: Testing image
FROM dev-dependencies as testing

# Set working directory
WORKDIR /app

# Copy source code
COPY . .

# Set test environment
ENV NODE_ENV=test

# Run tests
CMD ["npm", "test"]

# Stage 7: Build analysis
FROM build as analyze

# Install build analysis tools
RUN npm install -g webpack-bundle-analyzer

# Analyze bundle
CMD ["npm", "run", "analyze"] 