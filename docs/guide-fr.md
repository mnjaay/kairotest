# Guide Kairotest en français

Kairotest organise vos campagnes de tests Robot Framework selon le risque, et ajuste cet ordre après chaque exécution. Il fonctionne aussi bien pour les applications web (Browser/Playwright) que pour les applications mobiles (Appium).

## Principe

À chaque campagne, Kairotest :

1. **Calcule un score** pour chaque cas de test : c'est une somme pondérée (méthode AHP) des critères que vous définissez, par exemple le risque métier, la criticité ou la fréquence d'utilisation.
2. **Exécute** les tests dans l'ordre de priorité. Les fonctionnalités en priorité absolue passent d'abord, puis les autres par score décroissant.
3. **Apprend** des résultats (feedback loop). Un échec fait monter le critère de feedback du test. Plusieurs succès consécutifs le font redescendre, sans jamais passer sous la note initiale de l'expert. Chaque environnement apprend séparément : un échec en dev ne change pas l'ordre en staging. Les tests ignorés et les erreurs d'infrastructure n'ont aucun effet sur les scores.
4. **Évalue la porte qualité.** Elle bloque (code retour 1) sauf si tous les tests sélectionnés dont le score atteint le seuil critique réussissent : un test critique ignoré (`SKIP`) ou touché par une erreur d'infrastructure (`ERROR`) bloque aussi. Elle bloque également si une erreur d'infrastructure empêche de vérifier le moindre test. Les autres échecs sont consignés sans bloquer.
5. **Conserve l'historique** dans une base SQLite propre au projet et produit un rapport HTML et un rapport PDF imprimable (dans `reports/`).

## Installation

Installez Kairotest dans un environnement virtuel, puis **activez-le dans chaque nouveau terminal** avant d'utiliser les commandes `kairotest` et `rfbrowser` :

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1         # Windows PowerShell
                                   # Windows cmd : .venv\Scripts\activate.bat
                                   # Linux / macOS : source .venv/bin/activate

pip install "kairotest[web]"       # projets web
rfbrowser init chromium            # navigateur Playwright (Node.js requis)

pip install "kairotest[mobile]"    # projets mobiles (Appium doit être installé à part)
```

Une fois l'environnement activé, l'invite commence par `(.venv)`.

> **« kairotest n'est pas reconnu comme nom d'applet de commande » ?** L'environnement virtuel n'est pas activé dans ce terminal : réactivez-le (voir ci-dessus). Sans activation, vous pouvez appeler les commandes par leur chemin (`.venv\Scripts\kairotest list`) ou utiliser `python -m kairotest`.
>
> **« L'exécution de scripts est désactivée sur ce système »** lors de l'activation dans PowerShell ? Autorisez les scripts locaux, une seule fois pour votre compte : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
>
> **Ne relancez pas `kairotest init` dans un projet existant** : cette commande sert à créer un nouveau projet dans un dossier vide. Vos fichiers seraient conservés, mais ceux du modèle d'exemple seraient ajoutés.

## Premier projet

```bash
kairotest init web mon-projet      # ou : kairotest init mobile mon-projet
cd mon-projet
kairotest list                     # ordre de priorité actuel
kairotest run --env demo           # le modèle web fonctionne tel quel
kairotest history                  # dernières campagnes
```

Un projet contient `kairotest.yaml` (la configuration), `test_cases.yaml` (les cas de test et leurs notes) et vos fichiers Robot.

## Configuration en français

Les clés en anglais sont la référence, mais les clés françaises sont acceptées. Une configuration écrite ainsi fonctionne :

```yaml
projet: {nom: MonProjet, version: "1.0"}
criteres:
  risque_metier:           {poids: 0.52, echelle: [1, 5]}
  criticite_fonctionnelle: {poids: 0.28}
  frequence_utilisation:   {poids: 0.12}
  complexite_technique:    {poids: 0.08}
regles:
  priorite_absolue: [authentification]
  seuil_critique: 4.0
  departage: [risque_metier, historique_anomalies, date_modification]
feedback: {critere: criticite_fonctionnelle, increment: 0.5, decrement: 0.25, seuil_stabilite: 3}
environnements:
  recette:
    type: web
    base_url: "${env:RECETTE_URL}"
    navigateur: chromium
  android:
    type: mobile
    capabilities: {platformName: Android, appPackage: com.exemple}
    apres_campagne: ["adb shell am force-stop com.exemple"]
base_de_donnees: .kairotest/history.db
rapports: reports
```

Et pour les cas de test :

```yaml
- nom: Auth_Valide                  # nom exact du test dans le fichier .robot
  fonctionnalite: authentification
  fichier: tests/authentification.robot
  criteres: {risque_metier: 5, criticite_fonctionnelle: 5, frequence_utilisation: 5, complexite_technique: 3}
```

| Clé anglaise | Alias français |
|---|---|
| `project` / `name` | `projet` / `nom` |
| `criteria` / `weight` / `scale` | `criteres` / `poids` / `echelle` |
| `rules` | `regles` |
| `absolute_priority`, `critical_threshold`, `tiebreaker` | `priorite_absolue`, `seuil_critique`, `departage` |
| `anomaly_history`, `last_modified` (départage) | `historique_anomalies`, `date_modification` |
| `feedback.criterion`, `stability_runs` | `critere`, `seuil_stabilite` |
| `environments`, `browser` | `environnements`, `navigateur` |
| `before_campaign`, `after_campaign` | `avant_campagne`, `apres_campagne` |
| `database`, `reports`, `runner.args` | `base_de_donnees`, `rapports`, `runner.arguments` |
| cas de test : `name`, `feature`, `file`, `criteria` | `nom`, `fonctionnalite`, `fichier`, `criteres` |

## Bon à savoir

- **Secrets** : `${env:NOM}` ou `${env:NOM:-valeur par défaut}` lit une variable d'environnement. Aucun mot de passe n'a besoin d'être écrit dans vos fichiers de configuration. Kairotest transmet les valeurs à Robot en mémoire, sans les écrire sur le disque. Les logs et rapports de Robot peuvent toutefois montrer un secret journalisé par un mot-clé ou présent dans un message d'erreur : utilisez les mots-clés prévus pour les secrets (`Fill Secret` avec Browser, par exemple).
- **Variable manquante** : sans valeur par défaut, elle ne bloque que l'environnement qui l'utilise.
- **Échec ou erreur d'infrastructure** : `FAIL` signifie que le test a échoué. `ERROR` signifie qu'il n'y a pas de verdict : Robot a planté, Appium ou le processus Playwright est arrêté, le test n'a pas démarré ou est introuvable. Les pannes d'Appium et de Playwright sont reconnues d'après le message d'erreur du test. Une application injoignable reste un `FAIL`.
- **Ordre par environnement** : `kairotest list --env NOM` affiche les scores appris dans cet environnement.
- **Modifier une note** dans `test_cases.yaml` réinitialise la valeur du critère et son plancher, dans tous les environnements. Une note inchangée garde la valeur apprise par le feedback.
- **Retirer un cas** du YAML le désactive, et son historique est conservé.
- **Une base par projet** : elle se trouve dans `.kairotest/history.db`. La variable `KAIROTEST_DB` permet de la placer ailleurs, par exemple sur un runner de CI pour qu'elle persiste entre les pipelines.
- **En CI** : le code retour vaut 1 si la porte qualité bloque, 0 sinon, et 2 en cas d'erreur de configuration. Le fichier `xunit.xml` de chaque campagne peut alimenter les rapports de tests de GitHub ou de GitLab.

## Variables reçues par les tests Robot

| Type d'environnement | Variables |
|---|---|
| tous | `KAIROTEST_ENV`, `KAIROTEST_ENV_TYPE`, `KAIROTEST_PROJECT`, et le contenu de `variables` |
| `web` | `BASE_URL`, `BROWSER`, `HEADLESS` |
| `mobile` | `REMOTE_URL`, `&{CAPABILITIES}`, et chaque capacité en MAJUSCULES (`appPackage` → `APP_PACKAGE`) |
| `generic` | seulement `variables` (API, bureau, base de données… avec n'importe quelle bibliothèque Robot) |
