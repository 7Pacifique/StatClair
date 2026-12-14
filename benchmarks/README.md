# Protocole de benchmark

Objectif : savoir, pour une version de WhatsApp et un téléphone donnés, quels fichiers WhatsApp laisse **intacts** et à **quelle étape** il dégrade les autres (envoi dans la discussion, ou publication du statut).

Critère de réussite : `statclair compare` annonce `IDENTICAL file` (ou `IDENTICAL video stream`).

## Matériel

- Un téléphone avec deux comptes : WhatsApp Messenger (publie) et WhatsApp Business (récupère la copie du statut). Un second téléphone convient aussi.
- Un **original sorti de l'appareil photo ou de la caméra**, jamais envoyé ni reçu par WhatsApp. Un fichier déjà passé par WhatsApp est déjà dégradé (tables JPEG de qualité 67 ou 74, côté long de 960 à 1280 px) et fausse la comparaison.
- Une photo, une vidéo de 10 à 15 s.

## Étapes

1. Générer les variantes sur le PC :

   ```
   statclair variants photo.jpg -o variantes
   statclair variants clip.mp4 -o variantes
   ```

   Pour une photo :

   - V1 : preset `status` (réplique de l'app)
   - V2 : preset `light`
   - V3 : copie de l'original, sans traitement

   Pour une vidéo (échelle de débits, de bas en haut) :

   - V1 : `app-like` (environ 0,5 Mb/s, référence de l'app)
   - V2 : `status` (plafond 3 Mb/s)
   - V3 : `status-hq` (plafond 6 Mb/s)
   - V4 : copie de l'original, sans traitement

   Pour tester la photo en vidéo statique : `statclair still photo.jpg -o variantes`.

   Pour chercher le débit que WhatsApp laisse passer, encoder la même vidéo à plusieurs débits cibles (par défaut 600, 1000, 1500 et 2000 kb/s, petit côté 720 px). `ladder` vise le débit demandé, en deux passes pour l'atteindre de près : le débit réel affiché après l'encodage doit en être proche. Le relever, car c'est lui qui compte, pas la valeur du nom de fichier :

   ```
   statclair ladder clip.mp4 -o variantes
   statclair ladder clip.mp4 --rates 800 1200 --width 1080 -o variantes
   ```

2. Copier les fichiers sur le téléphone sans passer par WhatsApp (câble USB ou stockage cloud).
3. Pour chaque variante, l'envoyer dans une discussion (votre propre numéro), **puis Transférer vers le statut**. Faire pareil pour toutes les variantes et noter si l'option **HD** était activée.
4. Récupérer **deux copies** par variante, en **nommant chaque fichier d'après sa variante dès le téléchargement** (par exemple `copie_L1000k.mp4`) : l'ordre des statuts peut prêter à confusion :
   - la copie « envoyée » : le fichier que WhatsApp Messenger a réellement téléversé dans la discussion. Il est conservé dans le dossier `Sent` des images ou des vidéos de WhatsApp (l'emplacement dépend de la version d'Android, par exemple `Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images/Sent`) ;
   - la copie du statut, récupérée sur le second compte.

   Avec l'option HD, le dossier `Sent` contient parfois **deux fichiers** pour le même média (probablement une version standard et une version HD, observation non vérifiée). Les récupérer tous les deux et noter leur taille.
5. Comparer sur le PC :

   ```
   statclair compare variantes\photo_V1_status.jpg copie_envoyee.jpg    # l'envoi a-t-il changé le fichier ?
   statclair compare copie_envoyee.jpg copie_statut.jpg                  # la publication du statut a-t-elle changé le fichier ?
   statclair compare variantes\photo_V1_status.jpg copie_statut.jpg      # bilan complet
   statclair compare copie_sent_hd.jpg copie_statut.jpg                  # le statut vient-il de la version HD ?
   statclair compare copie_sent_standard.jpg copie_statut.jpg            # ou de la version standard ?
   ```

6. Mesurer la perte de qualité **avant même de publier** (pour savoir si c'est l'outil ou WhatsApp qui dégrade), puis de nouveau avec la copie du statut :

   ```
   statclair quality clip.mp4 variantes\clip_V2_status.mp4
   statclair quality clip.mp4 copie_statut_V2.mp4
   ```

   Pour les vidéos, `quality` corrige seul un décalage d'images et affiche une note ou un avertissement si les images ne correspondent pas : en tenir compte avant d'interpréter les chiffres.

   SSIM vaut 1,0 pour un fichier identique. Au-dessus de 0,98, la perte est très faible ; sous 0,90, elle est visible. Ces seuils sont indicatifs.

7. Noter le résultat dans `results_template.csv` (une ligne par essai).

## Chercher le seuil avec peu d'essais

Le résultat est monotone : si un débit est ré-encodé par WhatsApp, tous les débits plus hauts le seront aussi ; s'il passe, les plus bas passent. Il est donc inutile de publier toutes les variantes d'un clip.

Pour savoir si le seuil porte sur le **débit** seul ou aussi sur le **poids** ou la **durée**, deux essais suffisent, avec des originaux de téléphone de durées différentes :

| Clip | Variante à publier | Si elle ressort intacte | Si elle est ré-encodée |
|------|--------------------|-------------------------|------------------------|
| Court (environ 10 s) | 1500 kb/s (environ 1,9 Mo) | le seuil dépend du poids | le seuil dépend du débit |
| Long (25 à 29 s, sans découpage) | 1000 kb/s (environ 4 Mo) | le seuil dépend du débit | le seuil dépend du poids |

```
statclair ladder court.mp4 --rates 1500 -o variantes4
statclair ladder long.mp4 --rates 1000 -o variantes4
```

**Résultat obtenu (un téléphone, une version de WhatsApp)** : le clip court à 1500 kb/s (2,5 Mo) a été ré-encodé, et le clip long à 1000 kb/s (4 Mo) est passé intact. Le seuil porte donc sur le débit, pas sur le poids. Les lignes qui suivent décrivent la méthode, utile pour d'autres téléphones ou versions.

Les deux essais donnent des réponses cohérentes si le seuil dépend du débit (clip court à 1500 ré-encodé, clip long à 1000 intact) ou du poids (l'inverse). Un résultat mixte indiquerait un seuil plus complexe, à creuser avec un troisième clip.

## Préciser le seuil entre 1,0 et 1,5 Mb/s

Même clip de 23 s que l'échelle de débits (`initial`, 720x1280), pour que seul le débit change : 1000 kb/s est passé intact, 1500 kb/s a été ré-encodé. On coupe l'intervalle en deux, un essai à la fois.

1. Encoder la variante. En une passe, le débit réel tombe un peu sous la cible sur ce clip (1137 kb/s pour 1200 demandés) : viser légèrement plus haut, et lire le débit affiché. `ladder` prévient quand il s'écarte de plus de 5 % de la cible, l'avertissement est alors normal.

   ```
   statclair ladder variantes2\initial_V4_original.mp4 --rates 1270 -o variantes6
   ```

   Fichiers déjà prêts : `variantes6\seuil_1206kbps.mp4` (1206 kb/s, résultat : ré-encodé) et `variantes6\seuil_1099kbps.mp4` (1099 kb/s, demandé avec `--rates 1160`, résultat : ré-encodé). Le seuil est donc entre 1023 et 1099 kb/s.

2. Publier par le chemin habituel (discussion en HD, puis Transférer), récupérer la copie sous le nom `copie_1206.mp4`, puis :

   ```
   statclair compare variantes6\seuil_1206kbps.mp4 copie_1206.mp4
   ```

3. Essai suivant selon le résultat :

   | Résultat à 1,2 Mb/s | Seuil | Essai suivant |
   |---------------------|-------|---------------|
   | Flux identique | entre 1,2 et 1,5 Mb/s | environ 1,35 Mb/s |
   | Ré-encodé | entre 1,0 et 1,2 Mb/s | environ 1,1 Mb/s |

   Ajuster `--rates` jusqu'à ce que le débit affiché tombe à moins de 2 % de la valeur voulue.

Hypothèse à garder en tête : la version standard fabriquée par WhatsApp tourne autour de 1,19 à 1,25 Mb/s. Le seuil pourrait être ce même débit, et le résultat à 1,2 Mb/s serait alors difficile à lire. Dans ce cas, un essai à 1,1 et un à 1,35 trancheront.

## Tester la photo en vidéo statique

À faire avec une photo **d'appareil photo** (jamais passée par WhatsApp), de préférence d'un format différent des essais précédents (par exemple 9:16 ou paysage).

1. Générer la version par défaut (CRF 22), et au besoin une autre qualité pour explorer :

   ```
   statclair still photo.jpg -o variantes5
   statclair still photo.jpg --crf 18 -o variantes5
   ```

   Les fichiers produits sont `photo_still.mp4` et `photo_still-crf18.mp4`.

2. Vérifier avant de publier : le débit affiché doit rester sous 0,9 Mb/s (l'outil prévient sinon), et la fidélité à la photo se mesure avec :

   ```
   statclair quality photo.jpg variantes5\photo_still.mp4
   ```

3. Publier chaque fichier de la même façon que pour les vidéos (discussion, puis Transférer), récupérer les copies en les nommant d'après leur version, puis comparer :

   ```
   statclair compare variantes5\photo_still.mp4 copie_still.mp4
   ```

   Attendu : `IDENTICAL video stream`.

## À noter à chaque essai

Version de WhatsApp, modèle du téléphone et Android/iOS, option HD activée ou non, verdicts des trois comparaisons, et les différences affichées (taille, qualité JPEG, débit...).

## Lecture des résultats

- Copie du statut identique à la version standard du dossier `Sent` : le statut ne ré-encode pas, la dégradation vient de l'envoi dans la discussion (constat fait sur une vidéo).
- Premier `compare` intact, deuxième modifié : c'est la publication du statut qui dégrade.
- Premier `compare` modifié : c'est déjà l'envoi dans la discussion qui dégrade (vérifier l'option HD).
- Tout intact : le fichier traverse. Noter ses paramètres comme référence.
- Si la variante est déjà dégradée **avant** la publication (`quality` bas sur le fichier de l'outil), c'est le préréglage qui est trop agressif, pas WhatsApp.
- Pour une vidéo, repérer le plus haut débit qui ressort intact : c'est le plafond que WhatsApp tolère sans ré-encoder.
- V1 modifié alors que le fichier de l'app passe intact : la différence ne vient pas des paramètres du fichier, mais probablement de la façon dont l'app le fait entrer dans WhatsApp.
