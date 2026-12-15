# StatClair

[![tests](https://github.com/7Pacifique/StatClair/actions/workflows/tests.yml/badge.svg)](https://github.com/7Pacifique/StatClair/actions/workflows/tests.yml)

Préparez vos photos et vos vidéos pour que le statut WhatsApp les publie **telles quelles**, sans les recompresser.

Quand on publie une vidéo en statut, WhatsApp en fabrique souvent une version réduite (par exemple 360×640 pour une vidéo de téléphone en 1080p), nettement plus floue. StatClair encode vos fichiers dans un format que WhatsApp laisse passer sans y toucher, et le vérifie : la commande `statclair compare` dit si la copie publiée est identique au fichier envoyé.

Tout se passe sur votre ordinateur : rien n'est envoyé sur internet.

![L'interface de StatClair prépare une photo et une vidéo : l'anneau se remplit, puis les deux fichiers sont prêts](docs/interface.gif)

## Ce qui a été vérifié

Mesures faites en publiant des fichiers en statut puis en récupérant la copie publiée (détails dans [benchmarks/OBSERVATIONS.md](benchmarks/OBSERVATIONS.md)) :

| Fichier publié | Résultat |
|----------------|----------|
| Vidéo jusqu'à environ 830 kb/s de débit vidéo | Publiée **intacte**, en 720×1280, 1280×720, 1080×1920 ou 1920×1080 (clips de 12 à 29 s) |
| Vidéo entre 830 et 1100 kb/s | Variable : intacte à 1023 kb/s un jour, réduite vers 890 kb/s un autre |
| Vidéo au-dessus de 1100 kb/s | Réduite par WhatsApp (360×640 à partir d'une source 1080p) |
| Photo transformée en vidéo fixe de 5 s (`statclair still`) | Publiée **intacte** (trois photos) |
| Photo JPEG, même préparée | Toujours réduite (côté long de 960 à 1016 px) |

Ces résultats viennent d'un seul téléphone et d'une seule version de WhatsApp, sur une dizaine de fichiers. WhatsApp ne documente pas ses seuils et peut les changer : le [protocole de benchmark](benchmarks/README.md) permet de les revérifier.

## Installation

Il faut Python 3.10 ou plus et [FFmpeg](https://ffmpeg.org/) (avec `ffprobe`) dans le `PATH`.

### Windows (PowerShell)

1. Installer Python et FFmpeg, puis **fermer et rouvrir** PowerShell :

   ```
   winget install Python.Python.3.12
   winget install Gyan.FFmpeg
   ```

   Avec l'installateur de python.org, cocher « Add python.exe to PATH ».

2. Vérifier que tout est reconnu :

   ```
   py --version
   ffmpeg -version
   ```

3. Récupérer le projet, créer un environnement virtuel et installer :

   ```
   git clone https://github.com/7Pacifique/StatClair.git
   cd StatClair
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -e .
   ```

   Si PowerShell refuse d'exécuter `Activate.ps1`, lancer d'abord `Set-ExecutionPolicy -Scope Process RemoteSigned`. Dans l'Invite de commandes (cmd), activer l'environnement avec `.venv\Scripts\activate.bat`.

### Linux / macOS

Installer FFmpeg avec le gestionnaire de paquets (`sudo apt install ffmpeg`, `brew install ffmpeg`), puis :

```
git clone https://github.com/7Pacifique/StatClair.git
cd StatClair
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Une fois l'environnement activé, la commande `statclair` est disponible. `python -m statclair` fait la même chose.

## Utilisation

### L'application de bureau

```
statclair shortcut
```

À lancer une seule fois : la commande crée une icône **StatClair** sur le Bureau et dans le menu Démarrer (sous Linux, dans le menu des applications). Un double-clic ouvre StatClair dans sa propre fenêtre, sans terminal ; fermer la fenêtre arrête StatClair. La fenêtre utilise Edge ou Chrome en mode application. `statclair app` fait la même chose depuis un terminal. Sous macOS, le raccourci n'est pas encore pris en charge : utilisez `statclair app`.

Il faut toujours Python et FFmpeg installés sur l'ordinateur : ce n'est pas encore une application autonome.

### L'interface dans le navigateur

```
statclair
```

Sans application, la commande ouvre l'interface dans un onglet du navigateur (Ctrl+C dans le terminal pour l'arrêter). Glissez-y vos photos et vos vidéos : les fichiers prêts à publier arrivent dans `Vidéos\StatClair` (`~/Videos/StatClair` sous Linux, `~/StatClair` sous macOS). Le bouton **Modifier** choisit un autre dossier, et ce choix est mémorisé ; l'option `-o` change le dossier pour une seule session.

Les photos deviennent des vidéos fixes de 5 s, les vidéos sont encodées avec le preset `status` et coupées en parties de moins de 30 s si besoin. L'interface n'est accessible que depuis l'ordinateur qui la lance.

### Publier en statut sans perte

1. **Copiez les fichiers sur le téléphone** tels quels (câble, Bluetooth, partage de proximité), sans les ouvrir dans un éditeur.
2. **Envoyez-les dans votre propre discussion** (« Vous ») : joignez le fichier depuis la Galerie, activez **HD**, puis envoyez.
3. **Transférez-les vers « Mon statut »** : appui long sur le message envoyé, Transférer, puis Mon statut.
4. **Publiez les parties dans l'ordre** si la vidéo a été coupée.

Ne retouchez rien dans WhatsApp : recadrer, couper, dessiner ou ajouter du texte l'oblige à réencoder le fichier. Pour une photo, publiez la vidéo préparée, jamais la photo d'origine.

### En ligne de commande

```
statclair video clip.mp4                  # vidéo prête pour le statut (preset "status")
statclair still photo.jpg                 # photo en vidéo fixe de 5 s
statclair compare envoye.mp4 copie.mp4    # WhatsApp a-t-il modifié le fichier ?
statclair quality original.mp4 sortie.mp4 # perte de qualité mesurée (SSIM, PSNR)
statclair probe clip.mp4                  # détails techniques d'une vidéo
statclair ladder clip.mp4                 # même vidéo à plusieurs débits, pour chercher le seuil
statclair variants photo.jpg              # variantes du protocole de benchmark
statclair photo photo.jpg                 # JPEG optimisé (WhatsApp le réduit quand même)
statclair presets                         # liste des presets
statclair app                             # l'interface dans sa propre fenêtre
statclair shortcut                        # icône sur le Bureau et dans le menu Démarrer
```

Les fichiers sont écrits dans `out/` (option `-o` pour changer). Les réglages d'un preset se modifient à la volée :

```
statclair video clip.mp4 --crf 21 --maxrate 800 --segment 0
statclair still photo.jpg --crf 20 --seconds 8
```

`statclair quality` compare un fichier à son original, y compris une photo avec sa vidéo fixe. Pour les vidéos, il détecte et corrige un décalage d'une ou deux images entre les deux fichiers, fréquent après un ré-encodage, qui ferait chuter le score.

## Presets

| Type  | Nom         | Principe |
|-------|-------------|----------|
| vidéo | `status`    | Défaut. H.264 High, petit côté 1080 px, ou 720 px pour une vidéo très animée (voir plus bas), plafond de 750 kb/s, AAC 128 kb/s, parties de 29,5 s au plus |
| vidéo | `status-hq` | Petit côté 1080 px, plafond de 6 Mb/s. WhatsApp le réduit : gardé comme référence de benchmark |
| vidéo | `app-like`  | Proche de la sortie de l'app PureStatus (petit côté 1080 px, environ 0,5 Mb/s). Dégrade les vidéos en mouvement : référence de benchmark |
| still | `still`     | Photo en vidéo de 5 s, petit côté 1080 px, 25 images/s, CRF 22, environ 0,35 à 0,6 Mb/s |
| photo | `status`    | Réplique de la sortie photo de PureStatus : côté long de 3840 px, qualité 80, progressif, sans métadonnées |
| photo | `light`     | Candidat plus léger : côté long de 1440 px, qualité 90, sans agrandissement |

**Définition choisie automatiquement.** WhatsApp regarde le débit, pas la définition. Le preset `status` encode donc d'abord avec un petit côté de 1080 px (1080×1920 ou 1920×1080). Si une partie atteint 90 % du plafond, c'est le plafond qui limite la qualité : la vidéo est alors encodée à nouveau avec un petit côté de 720 px, qui répartit le même débit sur moins de pixels. Une vidéo calme (texte, écran, paysage) garde la meilleure netteté, une vidéo très animée la version qui encaisse le mieux le mouvement. `--width` impose une taille fixe.

**Traitements communs.**

- Photos : orientation EXIF appliquée, profil couleur converti en sRGB, métadonnées retirées.
- Vidéos : taille réglée sur le petit côté (largeur d'une vidéo verticale, hauteur d'une horizontale), jamais agrandie ; couleurs en BT.709, plage limitée (une vidéo HD qui ne précise pas ses couleurs, comme un montage ou un enregistrement d'écran, est lue comme BT.709) ; 30 images/s au plus ; vidéos longues coupées en parties **égales** de moins de 29,5 s.

## Limites connues

- Le plafond de 750 kb/s est une moyenne visée, pas une limite stricte : une vidéo très animée peut le dépasser de quelques pour cent. La marge tient compte de la plus basse réduction observée (vers 890 kb/s), mais WhatsApp peut encore changer son seuil.
- Deux encodages de la même vidéo ne donnent pas exactement le même fichier (x264 sur plusieurs cœurs, avec plafond de débit). Pour `statclair compare`, gardez le fichier réellement envoyé.
- Les vidéos HDR (iPhone, certains Android) ne sont pas converties en SDR : les couleurs peuvent paraître ternes.
- Une vidéo déjà compressée est ré-encodée : partez de l'original quand c'est possible.
- Une photo publiée comme photo est toujours réduite par WhatsApp, même préparée : passez par `still`.

## Développement

```
pip install -e ".[dev]"
pytest
```

Les tests demandent FFmpeg. Ils tournent automatiquement sur GitHub (Linux et Windows, Python 3.10 et la version la plus récente) à chaque envoi.

Sous Windows, si les tests signalent `ffmpeg not found in PATH` alors que FFmpeg est installé, le terminal a gardé l'ancien `Path` : fermez toutes les fenêtres de VS Code et rouvrez-les, ou rechargez le `Path` dans le terminal courant puis réactivez l'environnement :

```
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
.venv\Scripts\Activate.ps1
```

## Feuille de route

- Résultats de benchmark sur d'autres téléphones et d'autres versions de WhatsApp
- Conversion des vidéos HDR en SDR
- Mesure VMAF en complément de SSIM et PSNR (`quality`)
- Presets chargés depuis des fichiers TOML
- Application autonome (installateur Windows avec FFmpeg inclus), utilisable sans Python

## Licence

[MIT](LICENSE). Projet développé par Pacifique, AI Software Builder.
