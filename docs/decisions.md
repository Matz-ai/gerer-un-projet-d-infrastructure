# Décisions du lot 1

**PostgreSQL 16 sous Docker**
Choix : une base relationnelle, car les données sont liées et demandent des droits fins ; Docker rend l'installation reproductible.
Écarté : Spark et Delta Lake, inutiles pour quelques milliers de lignes ; SQLite, qui n'a pas de rôles.

**Port 5433, sur 127.0.0.1 seulement**
Choix : la base RH n'est pas joignable depuis le réseau, et le port 5432 est souvent déjà pris.
Écarté : la syntaxe habituelle `5432:5432`, qui écoute sur toutes les interfaces.

**Trois schémas et trois rôles**
Choix : chaque rôle a le minimum utile ; un mot de passe Power BI volé ne donne ni les noms ni les salaires.
Écarté : un seul compte administrateur, plus simple mais sans aucune barrière.

**Pas de prime individuelle dans Power BI**
Choix : coût par département, car prime ÷ taux = salaire. Limite : un département avec un seul bénéficiaire révèle encore le sien.
Écarté : montrer le montant par personne ; masquer les petits groupes reste à décider au lot 5.

**Règles métier dans une table**
Choix : on change une valeur puis on relance ; le taux utilisé est gardé avec chaque résultat.
Écarté : des constantes dans le code, qui obligeraient à passer par un développeur.

**Calcul en une requête SQL**
Choix : les données sont déjà en base, une requête suffit et les salaires n'en sortent pas.
Écarté : pandas, qui ferait un aller-retour des données pour le même résultat.

**Relance : supprimer puis réinsérer, dans une transaction**
Choix : pas de doublon, et si le calcul échoue l'ancien résultat reste en place.
Écarté : `ON CONFLICT DO UPDATE`, qui laisserait la ligne d'un salarié retiré du fichier.

**Trajet trop long ou distance inconnue : « à vérifier », prime à 0**
Choix : on signale l'écart aux RH et on ne paie rien avant leur réponse. Pile 15 ou 25 km est accepté (« maximum »). **À valider avec Juliette.**
Écarté : refuser automatiquement (l'erreur peut venir de l'adresse) ou payer quand même (coût gonflé).

**« Dans l'année » = 12 mois glissants**
Choix : les 12 mois finissant à la date de calcul, comme l'historique demandé. **À valider avec Juliette.**
Écarté : l'année civile, presque vide en janvier.

**Simulateur à graine fixe**
Choix : même graine, mêmes salariés et même date donnent les mêmes activités, donc une démo reproductible. La durée découle de la distance et de la vitesse.
Écarté : Faker ou un tirage libre, qui donneraient des vitesses absurdes.

**Tests sur la vraie base, transaction annulée**
Choix : on teste le vrai SQL, les vraies contraintes et les vrais droits.
Écarté : une fausse base simulée en Python, qui ne prouverait rien sur le SQL.
