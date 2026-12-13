# QuietApps

*English version: [README.md](README.md)*

Profils par application pour le clavier be quiet! Light Mount sous KDE Plasma (Wayland),
au-dessus de [QuietLinux](https://github.com/xSTYX19x/QuietLinux).

- **Touches M1–M5** : une touche « pilotée » est réglée une fois dans le clavier pour ne rien
  envoyer d'elle-même (action « ouvrir le site https://quietapps.invalid/Mx », que seul un
  programme du PC exécute ; n'active pas le service de QuietLinux, qui ouvrirait ce site). Le clavier signale l'appui
  sur son interface constructeur ; QuietApps fait l'action de l'application au premier plan
  (raccourci clavier simulé, touche multimédia ou commande), sinon l'action par défaut.
- **Éclairage** : une application peut allumer des touches (mode temps réel de QuietLinux,
  rien n'est écrit dans la mémoire du clavier). En la quittant, l'effet enregistré revient.
  Avec « comme l'effet du clavier », les autres touches et les barres prennent la couleur de
  fond de l'effet enregistré. Le clavier n'a qu'une couche d'éclairage : si cet effet est
  « réactif », QuietApps le recrée (la touche pressée s'allume puis revient en fondu). Il lit
  pour cela le numéro de chaque touche pressée, jamais le caractère, et n'enregistre rien.
- **Réglages du clavier** (effets, réassignation de toutes les touches, macros, mode jeu) :
  bouton « Réglages du clavier », qui ouvre QuietLinux, l'équivalent d'IO Center.

## Fichiers

| Où | Quoi |
|---|---|
| `~/.config/quietapps/config.json` | profils (modifiés par la fenêtre) |
| `~/.config/quietapps/sauvegarde-clavier-origine.toml` | réglages du clavier avant QuietApps (`quietlinux apply FICHIER` pour revenir) |
| `~/.local/share/quietapps` | programme |
| `~/.local/share/kwin/scripts/quietapps` | script KWin qui signale la fenêtre active |
| `~/.config/systemd/user/quietapps.service` | service |

## Commandes

```sh
./install.sh                       # installer / mettre à jour
./install.sh --remove              # désinstaller
journalctl --user -u quietapps -f  # voir ce que fait le service
quietlinux bind M1 default         # rendre à M1 son action d'usine (lecture/pause)
```
