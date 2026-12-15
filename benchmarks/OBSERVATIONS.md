# Observations initiales

Mesures faites sur des fichiers produits par PureStatus (version gratuite, avec logo incrusté), publiés en statut depuis WhatsApp Messenger. Les copies ont été récupérées sur WhatsApp Business, sur le même téléphone. Échantillon très limité : trois vidéos, deux photos.

## Vidéos

| Média | Sortie de l'app | Copie du statut |
|-------|-----------------|-----------------|
| Photo en vidéo statique (source JPEG 3048x4064, qualité 100) | H.264 High 4.0, 1080x1440, 25 images/s, 5 s, 199 kb/s, sans audio | Flux vidéo identique (empreinte MD5 des paquets) ; conteneur réécrit, balises d'encodeur retirées |
| Clip de rue | H.264 High, 1080x810, 25 images/s, 5 s, environ 538 kb/s, sans audio | Flux vidéo identique |
| Photo + sticker + musique | H.264 High 4.0, 1080x1440, 29,97 images/s, 29,93 s, 441 kb/s + AAC-LC 130 kb/s | Fichier identique octet pour octet |

## Photos (mode photo de l'app)

| Source | Sortie de l'app | Copie du statut |
|--------|-----------------|-----------------|
| 3048x4064, qualité environ 95, profil Display P3 | 2880x3840, qualité 80, progressif, 4:2:0, sans profil ni EXIF, 493 Ko | Non disponible |
| 1920x2560, qualité environ 67 | 2880x3840, qualité 80, progressif, 4:2:0, sans profil ni EXIF, 1,1 Mo | Fichier identique octet pour octet |

La sortie a la même signature sur les deux photos, quelle que soit la taille de la source : l'app réduit ou agrandit vers 2880x3840. Hors logo, la fidélité mesurée avec la source est très élevée quand la source est plus grande (PSNR de la luminance d'environ 49 dB) et plus faible quand l'app agrandit (environ 39 dB).

## Premier benchmark par le chemin normal (photo)

Une photo de 1927x2560, envoyée par le chemin normal : fichier dans une discussion, puis Transférer vers le statut. Copie du statut récupérée sur WhatsApp Business. Option HD non notée.

| Variante envoyée | Après l'envoi dans la discussion | Copie du statut |
|------------------|----------------------------------|-----------------|
| V1 : 2890x3840, qualité 80, 598 Ko (preset `status`) | 1926x2560, table qualité 67, 244 Ko | 723x960, même table, 60 Ko |
| V2 : 1084x1440, qualité 90, 223 Ko (preset `light`) | non mesuré | 963x1280, qualité 74, 104 Ko |
| V3 : original 1927x2560, 249 Ko | non mesuré | 813x1080, 69 Ko |

Constats :

- Les deux étapes dégradent : l'envoi ramène le côté long de 3840 à 2560 px et recompresse en qualité 67 ; le statut ramène ensuite à 960 px sans changer la table de compression.
- Les tailles finales ne suivent pas une règle simple (960, 1080 et 1280 px de côté long selon la variante).
- L'original V3 était lui-même déjà passé par WhatsApp (même table de qualité 67 que la sortie de l'envoi), donc ce test ne dit rien sur un vrai original d'appareil photo.
- Un fichier de 3840 px ne survit donc pas à l'envoi par le client WhatsApp, alors que le fichier de l'app, en 2880x3840, ressortait du statut intact. L'app fait vraisemblablement entrer le fichier dans WhatsApp autrement que par le client (hypothèse non vérifiée).

## Photo en vidéo statique par le chemin normal

Une photo transformée par `statclair still` (vidéo statique de 5 s, 160 Ko), envoyée dans une discussion puis transférée en statut. `statclair compare` entre le fichier préparé et la copie du statut : **flux vidéo identique**, seul le conteneur a été réécrit (159 384 octets au lieu de 160 105). Un seul essai, sur une photo.

## Vidéo d'origine de téléphone

Source : 1920x1080 enregistrée à la verticale (affichée en 1080x1920), H.264 High, 20 Mb/s, 23 s, 29,8 images/s à fréquence variable, BT.709. Les variantes vidéo sont encodées à 1080x1920 avec des plafonds de 0,7, 3 et 6 Mb/s. Les mesures de qualité faites avec la première version de `statclair quality` sont à écarter : cette version associait mal les images dans le temps. À refaire avec la version corrigée.

Qualité de la variante à 1000 kb/s (720x1280) mesurée contre l'original, après correction automatique d'un décalage d'une image : SSIM 0,924 et PSNR 29,1 dB. Avant la correction, la même mesure donnait 0,901 et 26,5 dB : le décalage d'une image expliquait environ 2,6 dB de l'écart.

Résultat de la variante V2 (`status`, 1080x1920, 3,1 Mb/s, 9,3 Mo, niveau 4.0), comparée à la copie reçue : WhatsApp l'a ré-encodée en **360x640**, niveau 3.0, 1,25 Mb/s, 4,0 Mo. L'audio est resté à environ 129 kb/s. Les fichiers de l'app qui passaient intacts étaient beaucoup plus légers (0,2 à 0,6 Mb/s, 0,13 à 2,2 Mo). Le seuil se situe donc entre ces valeurs, sans qu'on sache encore s'il porte sur le débit, sur le poids ou sur la durée.

## Dossier `Sent` : une version HD et une version standard (vidéo V2)

Envoi en HD de la variante V2 (1080x1920, 3,1 Mb/s, 9,3 Mo) dans une discussion. Le dossier `Sent` contient deux fichiers :

| Fichier | Résolution | Débit vidéo | Poids | Niveau |
|---------|------------|-------------|-------|--------|
| Version HD | 720x1280 | 3,05 Mb/s | 9,2 Mo | 3.1 |
| Version standard | 360x640 | 1,25 Mb/s | 4,0 Mo | 3.0 |

La copie du statut (WhatsApp Business) est **identique octet pour octet à la version standard**. Le statut ne ré-encode donc rien : il réutilise la version réduite créée au moment de l'envoi dans la discussion. Même constat probable pour les photos (copie envoyée en 1926x2560, copie du statut en 723x960). Un seul essai vidéo.

Ce que cela explique : la qualité semble correcte dans la discussion (on y voit la version HD) puis chute dans le statut (qui utilise la version standard).

## Échelle de débits en 720x1280 (même clip de 23 s)

Quatre variantes encodées avec `statclair ladder`, envoyées en HD dans une discussion, copies récupérées sur WhatsApp Business.

| Variante (débit vidéo réel) | Résultat |
|-----------------------------|----------|
| 600 kb/s (environ 0,62 Mb/s, 2,15 Mo) | Flux identique : seul le conteneur est réécrit |
| 1000 kb/s (1,02 Mb/s, 3,36 Mo) | Flux identique (confirmé) |
| 1500 kb/s (1,54 Mb/s, 4,85 Mo) | Ré-encodé en 360x640, environ 1,25 Mb/s, 4,0 Mo |
| 2000 kb/s (2,05 Mb/s, 6,34 Mo) | Ré-encodé en 360x640, environ 1,25 Mb/s, 4,0 Mo |

Note : les copies de 1000 et 1500 kb/s avaient été téléchargées dans un ordre permuté. Après vérification, la copie nommée `3.mp4` est bien celle du fichier à 1000 kb/s (flux identique, 12 140 octets de moins que la source, comme pour 600 kb/s). Le résultat à 1500 kb/s (ré-encodé en 360x640) repose sur la copie restante et reste à reconfirmer.

Lecture : le seuil se situe entre 1,0 et 1,5 Mb/s de débit vidéo, soit autour du débit de la version standard fabriquée par WhatsApp (environ 1,25 Mb/s). Une vidéo dont le débit reste sous ce niveau n'est pas ré-encodée, quelle que soit sa résolution (720x1280 ici, 1080x1440 pour les fichiers de l'app). Les essais sur trois clips de durées différentes indiquent que ce seuil porte sur le débit vidéo, et non sur le poids ni la durée (voir plus bas).

## Deux autres clips (essais de durée)

| Clip | Fichier publié | Résultat |
|------|----------------|----------|
| Court, 12 s | `L1500k-720w`, 1,39 Mo (envoyé sans l'option HD) | Flux identique |
| Long, environ 28 s | `L1000k-720w`, 3,99 Mo | Flux identique |

Réserve sur l'essai court : le 1500 kb/s n'était qu'un plafond, et le contenu étant facile à compresser, le fichier ne pesait que 1,39 Mo (environ 0,9 Mb/s au total pour 12 s). Il n'a donc pas testé un débit supérieur à 1,5 Mb/s, et ne départage pas un seuil sur le débit d'un seuil sur le poids. `statclair ladder` vise désormais le débit demandé (et non plus seulement un plafond) pour que ce type d'essai soit interprétable. Il a en revanche été envoyé sans l'option HD, et le flux est resté identique.

L'essai long confirme que la configuration 720x1280 à environ 1 Mb/s passe pour un fichier de 4 Mo, proche du poids de la version standard fabriquée par WhatsApp.

Essai court refait avec la version corrigée de `ladder` (le débit visé est atteint) : clip de 12,4 s, variante `L1500k-720w`, 720x406, 1,50 Mb/s, **2,5 Mo**. Résultat : **ré-encodé** par WhatsApp en 638x360, niveau 3.0, 1,19 Mb/s, 2,0 Mo.

Conclusion : un fichier de 2,5 Mo a été ré-encodé alors qu'un fichier de 4 Mo (clip long à 1 Mb/s) est passé intact. Le seuil ne dépend donc **pas du poids** : il porte sur le **débit vidéo**, entre environ 1,0 Mb/s (intact) et 1,5 Mb/s (ré-encodé), quelle que soit la durée. La version standard fabriquée par WhatsApp tourne autour de 1,2 Mb/s, avec 360 px sur le petit côté.

## Préciser le seuil (même clip de 23 s, 720x1280)

| Débit vidéo réel | Poids | Résultat |
|------------------|-------|----------|
| 1023 kb/s | 3,4 Mo | Flux identique (échelle précédente) |
| 1099 kb/s | 3,6 Mo | Ré-encodé en 360x640, niveau 3.0, 1,21 Mb/s, 3,9 Mo |
| 1206 kb/s | 3,9 Mo | Ré-encodé en 360x640, niveau 3.0, 1,20 Mb/s, 3,9 Mo |
| 1541 kb/s | 4,9 Mo | Ré-encodé en 360x640 (échelle précédente) |

Le seuil se situe donc entre 1023 et 1099 kb/s de débit vidéo (entre 1,15 et 1,23 Mb/s si on compte l'audio à 129 kb/s). Rien ne permet encore de dire lequel des deux WhatsApp regarde.

Ce que WhatsApp produit quand il ré-encode est toujours la même chose : 360x640, niveau 3.0, environ 1,2 Mb/s, quel que soit le débit d'entrée. À 1099 kb/s, la copie est même **plus lourde** que l'original (3,9 Mo contre 3,6 Mo), avec deux fois moins de définition.

Conséquence pratique : le préréglage `status` plafonnait à 1000 kb/s, juste sous le seuil. Il est passé à 900 kb/s pour garder une marge. Mesuré sur ce clip contre l'original (20 Mb/s), le coût est négligeable : SSIM 0,924 à 1023 kb/s, 0,921 à 892 kb/s, contre 0,898 pour la version 360x640 de WhatsApp.

Validation du nouveau réglage par le chemin normal (discussion, puis Transférer) : `statclair video` sur ce clip donne 720x1280, 920 kb/s, 2,9 Mo. Résultat : **flux identique**, seul le conteneur est réécrit.

Deuxième clip avec le réglage à 900 kb/s : original de 44,4 s, 1080x1920, 5,5 Mb/s, coupé par `statclair video` en deux parties de 22,2 s (720x1280, 845 et 828 kb/s, 2,6 Mo chacune). Résultat : **flux identique** pour les deux parties.

## Fidélité de la photo en vidéo statique (1080 de large, 5 s)

Mesurée avec `statclair quality` (photo contre première image de la vidéo). Trois photos d'appareil, débits réels de la vidéo :

| Réglage | Débit vidéo | SSIM (de 3 photos) |
|---------|-------------|--------------------|
| CRF 26 (ancien défaut) | 217 à 385 kb/s | 0,976 à 0,979 |
| CRF 24 | 282 à 473 kb/s | environ 0,981 |
| `still`, CRF 22 (défaut) | 353 à 579 kb/s | 0,983 à 0,984 |
| CRF 20 | 445 à 698 kb/s | environ 0,985 |
| Sortie de PureStatus (une photo) | 199 kb/s | 0,985 |

Tous restent sous 0,7 Mb/s, donc sous le seuil de ré-encodage observé pour les vidéos (entre 1,0 et 1,5 Mb/s).

Vérification complète par le chemin normal (discussion, puis Transférer), sur une deuxième photo d'appareil (1080x1440) :

| Réglage | Débit vidéo | Poids | Résultat |
|---------|-------------|-------|----------|
| CRF 26 | 306 kb/s | 189 Ko | Flux identique |
| CRF 22 | 456 kb/s | 281 Ko | Flux identique |

Fidélité du CRF 26 sur cette photo : SSIM 0,980, PSNR 37,2 dB. Avec deux photos et deux réglages passés intacts, le CRF 22 devient le réglage par défaut de `still`. Les CRF 20 et en dessous n'ont pas été publiés.

## Vidéo horizontale : la définition ne compte pas (14 décembre)

Démo de StatClair (montage de 28,8 s, horizontal, fonds sombres unis), encodée avec les réglages de `status` (CRF 20, plafond 900 kb/s) à deux définitions. Envoi en HD dans la discussion « Vous », transfert vers Mon statut, copies récupérées sur WhatsApp Business.

| Fichier envoyé | Débit vidéo | Résultat |
|----------------|-------------|----------|
| 1280x720 | 490 kb/s, 2,2 Mo | Flux identique : seul le conteneur est réécrit |
| 1920x1080 | 589 kb/s, 2,6 Mo | Flux identique : seul le conteneur est réécrit |

Lecture : même en 1920x1080, une vidéo sous le seuil de débit n'est pas touchée. WhatsApp ne regarde donc pas la définition. Le preset `status` règle désormais le **petit côté** au lieu de la largeur, qui réduisait une vidéo horizontale à 720x406.

Quelle définition choisir sous le plafond de 900 kb/s ? Fidélité (SSIM) mesurée contre l'original affiché en plein écran :

| Vidéo | Petit côté 720 | Petit côté 1080 |
|-------|----------------|-----------------|
| Démo (écrans fixes, texte), 490 et 589 kb/s | 0,989 | 0,996 |
| Clip de téléphone de 23 s, très animé, 919 et 893 kb/s | 0,949 | 0,944 |

Le 1080 gagne quand la vidéo reste sous le plafond, le 720 quand elle le touche. D'où le choix automatique de `status` : 1080 d'abord, puis 720 si l'encodage atteint 90 % du plafond.

Même jour, une troisième photo (portrait de 3048x4064) transformée par `statclair still` (1080x1440, 393 kb/s) puis publiée : **flux identique**. La même photo envoyée telle quelle ressort du statut en 762x1016.

Autre constat du même jour, sur une vidéo de téléphone en 720p (1280x720 tournée) envoyée sans StatClair : la copie du statut était en **478x850** à 1,46 Mb/s, et non en 360x640 vers 1,2 Mb/s comme pour la source en 1080p. La version standard de WhatsApp dépend donc de la source (ou a changé). Un seul essai.

Défaut corrigé au passage : une vidéo HD sans étiquette de couleurs (montage, enregistrement d'écran) était lue comme BT.601 puis convertie en BT.709. La conversion décalait légèrement les couleurs et ajoutait un bruit que l'encodage étirait en rayures horizontales sur les fonds sombres unis. Ces vidéos sont maintenant lues comme BT.709.

## Vidéo verticale en 1080x1920 (15 décembre)

C'est la première définition essayée par le preset `status` pour une vidéo de téléphone. Deux fichiers tirés de la démo, recadrée en vertical : l'un ordinaire, l'autre juste sous le débit (810 kb/s) à partir duquel `status` repasse en 720 px. Même chemin de publication que les essais précédents.

| Fichier envoyé | Débit vidéo | Durée | Résultat |
|----------------|-------------|-------|----------|
| 1080x1920 | 608 kb/s, 2,7 Mo | 28,8 s | Flux identique : seul le conteneur est réécrit |
| 1080x1920 | 805 kb/s, 2,4 Mo | 20 s | Flux identique : seul le conteneur est réécrit |

Lecture : les quatre définitions que `status` peut produire pour une vidéo 16:9 (1080x1920, 1920x1080, 720x1280, 1280x720) ont maintenant été publiées intactes.

## Une partie réduite sous l'ancien seuil (15 décembre)

Vidéo SQLair (1080x1920, 43,2 s, 9,4 Mb/s), coupée en deux parties de 21,6 s par le preset `status` alors plafonné à 900 kb/s. Les deux parties touchaient le plafond et sont donc sorties en 720x1280.

| Partie | Débit vidéo | Avec l'audio | Copie du statut |
|--------|-------------|--------------|-----------------|
| 0 | environ 890 kb/s | environ 1030 kb/s | Ré-encodée en 360x640, niveau 3.0, 1007 kb/s, 3,1 Mo |
| 1 | 834 kb/s | 965 kb/s | Non réduite : 720x1280, mêmes images clés, même flux audio |

Réserve : les fichiers envoyés venaient d'un autre passage de l'encodage que ceux conservés. x264 ne redonne pas exactement le même fichier d'un passage à l'autre (895 à 898 kb/s pour la partie 0 sur trois essais, 890 pour le fichier conservé). Le débit de la partie 0 envoyée est donc approché, et le flux vidéo de la partie 1 n'a pas pu être vérifié par empreinte.

Lecture : ce résultat contredit les essais précédents, où 920 et 1023 kb/s passaient intacts. Les pics de débit ne l'expliquent pas (la partie 1 en a d'aussi hauts). La version réduite est aussi plus légère qu'avant (environ 1,0 Mb/s au lieu de 1,2). Un seuil abaissé par WhatsApp, vers 1 Mb/s audio compris, est compatible avec ces deux fichiers, mais un seul essai ne le prouve pas. Une option HD ou une retouche différente à l'envoi reste possible.

Le plafond de `status` passe de 900 à 750 kb/s. Coût mesuré contre l'original, à 1080x1920 (SSIM) :

| Version | Partie 0 | Partie 1 |
|---------|----------|----------|
| Plafond 900 kb/s | 0,982 | 0,981 |
| Plafond 750 kb/s (751 et 707 kb/s réels) | 0,981 | 0,980 |
| Copie 360x640 de WhatsApp | 0,969 | |

Validation le même jour : les deux parties réencodées avec le plafond de 750 kb/s (720x1280, 751 et 702 kb/s) ont été publiées puis récupérées. Résultat : **flux identique** pour les deux, seul le conteneur est réécrit.

## Ce qu'on en retient

- Un fichier conforme n'est pas modifié par le statut, ni en vidéo ni en photo (sur ces échantillons).
- La résolution « HD » de l'app est une largeur de 1080 px pour la vidéo ; les débits sont bas (200 à 600 kb/s).
- Le profil couleur de la photo est retiré sans conversion apparente (les valeurs de couleur sont quasi inchangées) : `statclair` convertit en sRGB à la place.

## Ce qu'on ne sait pas encore

- Comment WhatsApp choisit la définition de sa version réduite : 360x640 pour une source 1080p, 478x850 pour une source 720p (un essai chacune).
- Si une définition très élevée (au-delà de 1920x1080) déclenche une recompression : la définition n'a pas joué jusqu'à 1920x1080.
- Si le comportement dépend de la version de WhatsApp ou du téléphone.
- Le débit exact du seuil (entre 1023 et 1099 kb/s lors des premiers essais, entre 834 et 890 kb/s environ le 15 décembre), s'il porte sur la vidéo seule ou sur le total avec l'audio, et s'il varie selon la version de WhatsApp ou le téléphone.
