# PrintXP autopilot

Every day at 12:23 UTC this finds a 3D printing story, writes and checks a script, makes a
20-35 second reel with a voiceover and an animated print, and posts it to Instagram.
It runs on GitHub, so your computer can be off.

## One-time setup

1. **Instagram:** switch the account to Creator or Business (Settings > Account type and tools).
2. **GitHub repository:** it must be public, because Instagram downloads the video from its
   free public page. In Settings > Pages, set Source to **GitHub Actions**.
3. **Instagram token:** at developers.facebook.com/apps create an app with Instagram, open
   Instagram > API setup with Instagram business login, and click **Generate token** next to
   your account. Allow content publishing.
4. **Claude API key:** create one at platform.claude.com and add credit.
5. **GitHub token:** create a fine-grained token for this repository only, with
   **Secrets: read and write** and the longest expiry offered. It lets the bot renew the Instagram token.
6. In Settings > Secrets and variables > Actions, add these secrets:

   | Name | Value |
   |---|---|
   | `IG_ACCESS_TOKEN` | from step 3 |
   | `ANTHROPIC_API_KEY` | from step 4 |
   | `SECRETS_PAT` | from step 5 |

7. In Actions > Daily reel > Run workflow, untick **Post** for a video-only trial. Run it
   again with Post ticked to publish the first one.
8. **Turn on daily posting:** in Settings > Secrets and variables > Actions > Variables, add
   `AUTOPILOT` with the value `on`. After that it runs by itself.

## Good to know

- **Pause:** change the `AUTOPILOT` variable to `off`.
- **Failures:** if no script passes the checks, nothing is posted that day, and GitHub emails you.
- **AI label:** each reel is posted with Instagram's AI label, since the voice is synthetic.
- **Change the time:** edit the `cron` line in `.github/workflows/daily.yml` (UTC).
- **Change the style or topics:** edit the instructions at the top of `story.py`.
- **If the GitHub token expires,** make a new one, or the Instagram token stops after 60 days.
