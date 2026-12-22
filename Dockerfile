# Build the Doris UI and serve it with nginx.
#
#   docker build -t doris-dhcp --build-arg VITE_GOOGLE_CLIENT_ID=<your-client-id> .
#   docker run -d -p 3000:80 -e DORIS_AGENT_URL=http://dhcp-server:8080 doris-dhcp
#
# VITE_GOOGLE_CLIENT_ID and the optional VITE_ORG_NAME (shown on the sign-in
# page) are baked into the bundle at build time;
# DORIS_AGENT_URL (where nginx proxies /api requests) is set at runtime.

FROM node:22-alpine AS build
WORKDIR /app
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
ARG VITE_GOOGLE_CLIENT_ID
ENV VITE_GOOGLE_CLIENT_ID=${VITE_GOOGLE_CLIENT_ID}
ARG VITE_ORG_NAME
ENV VITE_ORG_NAME=${VITE_ORG_NAME}
RUN npm run build

FROM nginx:alpine
COPY docker/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --chmod=755 docker/15-agent-upstream.envsh /docker-entrypoint.d/15-agent-upstream.envsh
COPY --from=build /app/dist /usr/share/nginx/html
ENV DORIS_AGENT_URL=http://localhost:8080
EXPOSE 80
