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

# Décisions du lot 2

**Anomalie bloquante = rien n'est chargé**
Choix : un identifiant, un salaire ou un mode faux fausse la prime ; la base garde le chargement précédent et la liste dit quoi corriger.
Écarté : charger les lignes saines et sauter les autres, ce qui ferait disparaître un salarié sans bruit.

**Avertissement = chargé mais signalé**
Choix : dates, adresse sans code postal, salaire inhabituel ou « Runing » (lu « Course à pied ») n'empêchent pas le calcul ; chaque cas est listé à chaque chargement.
Écarté : corriger en silence, ou tout bloquer pour une date de naissance qui ne sert à rien.

**Colonnes RH gardées : le strict nécessaire**
Choix : identifiant, nom, prénom, BU, salaire, mode, adresse ; naissance, embauche, contrat et congés sont contrôlés puis jetés (minimisation RGPD).
Écarté : tout charger « au cas où », une fuite exposerait des données sans usage.

**Le fichier fait foi**
Choix : un salarié absent du fichier, et le jeu fictif, sont retirés avec leurs activités et résultats, dans la même transaction.
Écarté : `ON CONFLICT` seul, qui laisserait des salariés partis ou fictifs dans le calcul.

**Aucune activité simulée pour les 66 salariés sans sport**
Choix : la simulation suit le déclaratif ; inventer des séances leur donnerait des journées bien-être sans fondement. Une vraie activité (lot 3) reste possible.
Écarté : quelques séances au hasard (choix du lot 1), qui gonflait le nombre de journées accordées.

**Google Maps Routes API, derrière une petite interface**
Choix : la Distance Matrix historique n'est plus ouverte aux nouveaux projets ; la classe n'a qu'une méthode, un faux client la remplace en test.
Écarté : appeler Google directement dans le calcul, intestable sans clé et sans réseau.

**Cache des distances par adresse et mode**
Choix : chaque trajet n'est payé qu'une fois, « aucun itinéraire » compris ; une adresse modifiée est recalculée.
Écarté : un cache par salarié, qui garderait une distance fausse après un déménagement.

**Sans clé : distance vide, trajet « à vérifier »**
Choix : on ne verse rien sur une distance qu'on ne connaît pas ; seuls marche et vélo sont contrôlés, la voiture ne coûte pas d'appel.
Écarté : une distance à vol d'oiseau par géocodage, qui enverrait quand même les adresses à un service et sous-estimerait le trajet.
