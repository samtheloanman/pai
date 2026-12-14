# Expert review: PAI phase plan + dual-boot / side-by-side recommendation

Date: 2026-11-27. Inputs: `docs/superpowers/plans/2026-11-24-security-first-private-headless.md` (the plan) and `docs/research/2026-11-27-dual-boot-side-by-side-stack-scout.md` (the scout). About 12 lookups: OSV API, `gh api` releases, and web search. Confidence: High = an official doc or advisory, or two independent sources. Medium = one expert source. Low = press or forum only.

## Question
Is the phase order, and the "side-by-side VM by default, dual-boot as an opt-in" recommendation, sound against expert practice and what changed in the last 30 days?

## Recommendation
Yes, mostly. Keep the phase order and keep the side-by-side VM as the default. Four facts in the scout and the plan need fixing:
1. Use the container-based bootc installer, not the `anaconda-iso` image type.
2. Asahi now supports M3, but only in a limited way.
3. Binding TPM unlock to PCR 7 alone is fragile.
4. Tailscale serve needs a minimum client version.

Nothing found blocks Phase 2, except that the Tailscale minimum-version pin should land in the same PR.

## Practices

| Practice | Why | Source | Conf. |
|---|---|---|---|
| Build installers with `image-builder` and the `bootc-installer` type, or Anaconda's kickstart `bootc` command. Do not use `anaconda-iso`. | osbuild says the standalone bootc-image-builder is being folded into image-builder. `anaconda-iso` is planned for removal in RHEL 11, and container-based installer ISOs are the stated replacement. | [osbuild deprecation notice](https://osbuild.org/docs/bootc/deprecation-notice/); [Red Hat Developer, 2026-06](https://developers.redhat.com/articles/2026/06/05/installing-red-hat-enterprise-linux-10-bootc-image-bootc) | High |
| Use the ostree backend for v1. Do not use composefs yet. | bootc's own docs call the composefs backend experimental and its on-disk format subject to change. Logically bound images are documented and kept across rollback on the ostree path. | [bootc composefs (experimental)](https://cgwalters.github.io/bootc/experimental-composefs.html); [RHEL 10 logically bound images](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/using_image_mode_for_rhel_to_build_deploy_and_manage_operating_systems/building-and-managing-logically-bound-images) | High |
| greenboot-rs: test a broken update both inside and outside the boot-count and grace window. | Rollback runs `bootc rollback`, but not after the 24-hour default grace period. RHEL-61158 reports a box left unbootable with no rollback. greenboot-rs v0.16.7 shipped 2026-11-24, and three releases came out in November. | [greenboot-rs](https://github.com/fedora-iot/greenboot-rs); [RHEL-61158](https://issues.redhat.com/browse/RHEL-61158) | Medium |
| TPM2 unlock: plan for systemd-pcrlock (covering PCR 7) plus a signed PCR 11 policy once UKIs arrive. Always enrol a recovery key. | fwupd firmware updates can change PCR 7. Upstream advice is to move away from binding the raw PCR 7 value. systemd issue 32946: a literal PCR 7 binding can be added silently alongside a signed policy. | [systemd-cryptenroll(1)](https://man7.org/linux/man-pages/man1/systemd-cryptenroll.1.html); [systemd-pcrlock(8)](https://man.archlinux.org/man/systemd-pcrlock.8.en.raw); [Arch talk page](https://wiki.archlinux.org/title/Talk:Systemd-cryptenroll) | Medium |
| Asahi on an M3 Max: still experimental and not a PAI target. | Merged into the installer 2026-09-06, behind Expert mode. No GPU acceleration, no display coprocessor (DCP) support, so no HDMI or sleep. llama.cpp would run on the CPU only. The scout says "M3 unsupported", which is out of date. | [Asahi blog, 2026-09](https://asahilinux.org/2026/09/m2-episode-1/); [Phoronix](https://phoronix.com/news/Asahi-Linux-Official-M3) | High |
| Mac lane: Lima with `vmType: vz` (headless) and UTM (GUI), running an arm64 qcow2. Run llama.cpp natively on the host with Metal, reached over LiteLLM. | Apple's Virtualization framework (VZ) has no Metal passthrough. Lima v2.3.0 (2026-11-06) and UTM v5.0.9 are active. | scout health table (live `gh` data) | Medium |
| LiteLLM: keep the v1.108.x LTS line pinned by digest, and bump to v1.108.20. | Checked against OSV: v1.108.17 is outside every affected range, including the 2026-10-27 batch (GHSA-7hp6-4w63-5g45 salt-key privilege escalation, fixed ≤1.104; GHSA-g5ff ≤1.95; GHSA-hhww ≤1.85) and GHSA-3cv6 SSRF (≤1.96). v1.108.18, .19 and .20 (2026-11-26/27) are bug fixes only, with no security notes. | [OSV litellm](https://osv.dev/list?q=litellm&ecosystem=PyPI); [releases](https://github.com/BerriAI/litellm/releases) | High |
| Presidio through the LiteLLM guardrail: `output_parse_pii` restores placeholders, but streaming is buffered into one final chunk, and the Anthropic-native path was broken. | Phase 4 already says "check streaming, else disable". Expect the buffered case: cloud routes lose token-by-token output. `output_parse_pii` does not scan the output for new PII. | [LiteLLM PII v2 docs](https://docs.litellm.ai/docs/proxy/guardrails/pii_masking_v2); [issue #22821](https://github.com/BerriAI/litellm/issues/22821) | Medium |
| Tailscale serve: require client ≥1.104.4. | TS-2026-014 to 017 (late October) cover SSH and `serve` with TLS. The "Tailworm" report names Headscale v0.29.5 as also affected. | [Tailscale security bulletins](https://tailscale.com/security-bulletins); [SecurityWeek](https://www.securityweek.com/tailscale-rushes-patches-after-uncoordinated-disclosure-of-tailworm-flaws/amp/) | High (Tailscale) / Low (Headscale scope) |
| Capacitor token storage: Ionic Secure Storage is end-of-life. Capawesome Secure Preferences is maintained but paid (its Insiders program). `@aparajita/capacitor-secure-storage` (MIT) looks stale (last push 2024-07 in a third-party index). | Phase 2 needs a Keychain/Keystore plugin. Decide before writing code. | [Capawesome Secure Preferences](https://capawesome.io/plugins/secure-preferences/); [alternatives post](https://capawesome.io/blog/alternative-to-ionic-secure-storage-plugin/) | Medium |
| Argon2id and sessions (Phase 1): OWASP minimum is m=19 MiB, t=2, p=1. Issue a new session ID at login. Add absolute and idle timeouts. Add "sign out everywhere" and passphrase change, both of which invalidate every session and device token. | OWASP Password Storage and Session Management cheat sheets. Phase 1 already lists the last two as not done. | [OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html); [OWASP Session Mgmt](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) | High |
| CrowdSec nftables bouncer, osquery, northpolesec Santa | All active per the scout's live data (CrowdSec v1.8.2, osquery 5.24.1, Santa 2026.10; google/santa is archived). I did not run a last-30-days incident search for these. | scout table | Medium |

## What changed in the last 30 days
- **LiteLLM:** v1.108.18, v1.108.19 and v1.108.20 released 2026-11-26/27 (bug fixes). An advisory batch was published 2026-10-27; the pin is not affected.
- **greenboot-rs:** v0.16.5 (11-04), v0.16.6 (11-19) and v0.16.7 (11-24). bootc v1.17.5 (11-20).
- **Tailscale:** Tailworm and the TS-2026-014 to 017 fixes are just outside the window (late October), with follow-up coverage on 2026-11-18. I found no November bulletin.
- **Asahi:** no M3 GPU news since September.
- **Not found:** a LiteLLM incident dated 2026-10-21, or anything from 2026-03, in OSV or the release notes. Those dates come from the plan; their source is open.

## Anti-patterns
- Using `bootc install to-disk` in the dual-boot lane, or shrinking partitions from PAI's own code. The scout already says this.
- Binding TPM unlock to PCR 7 only, with no recovery key.
- Shipping the composefs backend in v1.
- Treating WSL2 as "PAI" without a "Lite" label.
- Using `tailscale serve` on clients older than 1.104.4.
- Leaving LiteLLM on a floating tag.

## Open questions
1. Where do the "2026-03" and "2026-10-21" LiteLLM incidents in the plan come from? Neither is in OSV.
2. Is `bootc-installer` mature enough on Fedora (not just RHEL) for "install alongside" partitioning? It needs a hands-on spike.
3. Is Headscale v0.29.x actually affected by Tailworm, and is there a patched release?
4. Which Capacitor secure-storage plugin: paid Capawesome, or a fork we vet ourselves?
5. Does the 24-hour grace period in greenboot-rs suit a box that may stay off for days?

## Plan changes recommended

| # | Phase / location | Change | Why | Conf. | Blocks? |
|---|---|---|---|---|---|
| 1 | Phase 0, LiteLLM pin line | Bump the digest to v1.108.20 and re-verify the cosign signature. Replace the "2026-03 / 2026-10-21" wording with the OSV check date and the advisory IDs checked. | Latest patch on the pinned LTS line; incident dates not traceable. | High | No |
| 2 | Phase 1, "Not done" note | Add: new session ID at login; absolute and idle expiry values stated; Argon2id parameters ≥ OWASP minimum, asserted in a test; "sign out everywhere" and passphrase change revoke all sessions and device tokens. | OWASP. A paired device has the owner's full rights, so revoking everything is the only recovery. | High | Should land before Phase 2 exposes the app over the tailnet |
| 3 | Phase 2, `tailscale serve` bullet | Pin and check Tailscale ≥1.104.4 in the setup and verify scripts. Mark Headscale "documented, not recommended" until a post-Tailworm release is confirmed. | TS-2026-014 to 017. | High / Low | **Yes, for Phase 2 sign-off** |
| 4 | Phase 2, Capacitor bullet | Name the secure-storage plugin and its licence before coding. Ionic Secure Storage is end-of-life. | Supply-chain and maintenance risk. | Medium | No |
| 5 | Phase 4, streaming bullet | State the expected result: masked cloud routes deliver one buffered chunk. Test the Anthropic-native path separately. Add output-side Presidio scanning (`presidio_filter_scope`) as an option. | LiteLLM docs and issue #22821. | Medium | No |
| 6 | Phase 8, `image-builder` line | Name the installer type: `bootc-installer` (container-based ISO) or kickstart `bootc`. Ban `anaconda-iso`. | osbuild deprecation. | High | No |
| 7 | Phase 8, "Decide ostree or composefs" | Decide now: use ostree for v1 and revisit composefs when it leaves experimental. | bootc docs. | High | No |
| 8 | Phase 8, TPM2 bullet | Enrol a recovery key always. Test a fwupd firmware update as well as an upgrade and a rollback. Track pcrlock and a signed PCR 11 policy as the target. | PCR 7 fragility. | Medium | No |
| 9 | Phase 8, greenboot bullet | Add tests for a failure after the grace period and a failure across more than one boot. Pin the greenboot-rs version. | RHEL-61158; three releases in November. | Medium | No |
| 10 | Scout §2, §3 and §5 (not the plan) | Change "BIB `--type anaconda-iso`" to "image-builder `bootc-installer`". Change "M3 unsupported" to "M3 Expert mode, no GPU or HDMI or sleep: excluded from v1". The owner's M3 Max therefore uses the Lima lane. | Facts out of date. | High | No |
