# ---- Stage 1: Dependencies Builder ----
FROM node:22-alpine AS builder

WORKDIR /app

RUN apk add --no-cache git

COPY package*.json ./
RUN npm install --omit=dev && npm cache clean --force

# ---- Stage 2: Non-root Runtime ----
FROM node:22-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production \
    PORT=3001 \
    SESSION_DIR=/app/auth_info_baileys \
    TZ=Asia/Jakarta

# Siapkan direktori sesi Baileys milik user non-root 'node' (UID 1000)
RUN mkdir -p /app/auth_info_baileys && chown -R node:node /app

COPY --from=builder --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node package*.json ./
COPY --chown=node:node src ./src

USER node

EXPOSE 3001

CMD ["node", "src/index.js"]
