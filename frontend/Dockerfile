# Build context is the repo root. The front end is built once, then served as static files.
FROM node:24-slim AS build
WORKDIR /srv/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
COPY lenses ../lenses
ARG VITE_BUILD=showcase
ARG VITE_API_URL=http://localhost:8765
ENV VITE_BUILD=$VITE_BUILD VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /srv/frontend/dist /usr/share/nginx/html
