FROM node:22-alpine AS webbuild
WORKDIR /web
COPY supervisor-web/package*.json ./
RUN npm install
COPY supervisor-web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=webbuild /web/dist ./web
ENV PORT=8080
CMD ["sh","-c","uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
