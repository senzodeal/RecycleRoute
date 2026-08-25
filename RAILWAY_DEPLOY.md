# RecycleRoute v2.7 — Railway Ready

## Architecture cloud
One public Railway service runs:
- FastAPI API
- React Supervisor UI
- WebSocket endpoints

A second Railway service provides:
- PostgreSQL + PostGIS

## Deployment
1. Put this folder in a GitHub repository.
2. In Railway, create a new project from that GitHub repository.
3. Add a PostGIS service from Railway's PostGIS template.
4. In the RecycleRoute service, define:
   - DATABASE_URL = the PostGIS connection URL, using the `postgresql+psycopg://` driver form.
   - JWT_SECRET = a long random secret.
5. Generate a public domain for the RecycleRoute service.
6. Open `/health`, then open the root URL.
7. On first login the prototype bootstrap creates the demo users and initial data.

Demo:
- superviseur / demo123
- chauffeur1 / demo123

## Making it a true Railway one-click template
After the two services are working in your Railway project:
1. Workspace Settings → Templates → New Template.
2. Generate the template from the project.
3. Keep both RecycleRoute and PostGIS services.
4. Replace secrets with Railway template-generated secrets.
5. Publish/share the template.
Railway then provides the final `Deploy on Railway` URL/button.
