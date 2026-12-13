FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY . .

ARG VITE_API_BASE_URL=
ARG VITE_USE_MOCK_FALLBACK=false
ARG VITE_VTU_PORTAL_URL=http://localhost:5174
ARG VITE_MAIN_APP_URL=http://localhost:5173

ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
ENV VITE_USE_MOCK_FALLBACK=${VITE_USE_MOCK_FALLBACK}
ENV VITE_VTU_PORTAL_URL=${VITE_VTU_PORTAL_URL}
ENV VITE_MAIN_APP_URL=${VITE_MAIN_APP_URL}

# 1. Build Main CampusPulse Dashboard -> /app/dist
RUN npm run build

# 2. Build Subpath VTU Portal for "/vtu/" on port 80 -> /app/dist-vtu-sub
RUN rm -rf /app/dist-vtu-sub \
    && VITE_VTU_BASE=/vtu/ VITE_MAIN_APP_URL=/ npm run build:vtu \
    && mv /app/dist-vtu /app/dist-vtu-sub

# 3. Build Standalone VTU Portal for root "/" on port 5174 -> /app/dist-vtu
RUN VITE_VTU_BASE=/ npm run build:vtu

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
COPY --from=builder /app/dist-vtu /usr/share/nginx/vtu-root
COPY --from=builder /app/dist-vtu-sub /usr/share/nginx/vtu-sub

EXPOSE 80 5174

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
