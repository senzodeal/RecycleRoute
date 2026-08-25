# Préparation du moteur de routage camion

RecycleRoute v2.7 conserve OSRM/itinéraires externes pour le prototype, mais la cible
professionnelle est un moteur routier auto-hébergé.

Options recommandées :
- Valhalla
- GraphHopper
- OSRM auto-hébergé

Pour les camions de collecte, le graphe devra intégrer :
- sens uniques
- interdictions de virage
- restrictions de poids/hauteur/largeur
- voies interdites aux camions
- pénalité de demi-tour
- préférence pour le côté de collecte
- pénalité de kilométrage sans collecte

PostGIS reste la base spatiale de référence; le moteur routier calcule les chemins sur le graphe.
