# Architecture RecycleRoute v2.0

## 1. Serveur central
- FastAPI
- PostgreSQL + PostGIS
- Redis pour cache / événements / temps réel
- WebSocket pour positions GPS et événements opérationnels
- moteur d'optimisation branché au backend

## 2. Interface superviseur
- React + Vite
- tableau de bord
- carte temps réel
- planification et réoptimisation
- flotte, chauffeurs, incidents, rapports

## 3. Application chauffeur
- React Native / Expo
- prochaine rue
- démarrer / pause / terminer
- position GPS
- incident
- vidage
- progression

## 4. Flux principal
1. Le superviseur crée une journée.
2. Le backend optimise et affecte les tronçons.
3. Chaque chauffeur reçoit sa tournée.
4. Le mobile envoie sa position.
5. Le serveur publie les mises à jour via WebSocket.
6. Une panne ou rue bloquée déclenche un recalcul.
7. Le superviseur voit la nouvelle affectation immédiatement.

## 5. Production
Avant exploitation réelle :
- authentification JWT complète
- HTTPS
- migrations Alembic
- politiques de sauvegarde
- journal d'audit
- tests de charge
- données officielles de camionnage
- hébergement du moteur routier


## État v2.1
Le moteur d'optimisation n'est plus un simple placeholder : il est désormais intégré dans `backend/app/optimizer.py`.
Le superviseur appelle `/api/optimize`, et l'application chauffeur envoie progression/incidents à l'API.
Les événements peuvent être diffusés en WebSocket aux superviseurs connectés.
