# Démarrage rapide

## Backend + PostgreSQL + Redis
Avec Docker installé :
```bash
docker compose up --build
```

API :
`http://localhost:8000`

Santé :
`http://localhost:8000/health`

## Interface superviseur
```bash
cd supervisor-web
npm install
npm run dev
```

## Application chauffeur
```bash
cd driver-mobile
npm install
npm start
```

Expo permet ensuite de tester sur Android ou iPhone.

## Remarque
Cette v2.0 pose la vraie architecture client-serveur.
Le moteur d'optimisation de la v1.0 doit ensuite être déplacé dans le backend v2.0.
