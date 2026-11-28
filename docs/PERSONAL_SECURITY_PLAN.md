# Personal Security & Ownership Plan

**Purpose:** HYBRID TRADES AI is intended for the owner's personal use, not public distribution.
**Security posture:** Demo-only during development. This document is a security plan, not a claim that protections are already implemented.

## Immediate repository protection
- Make the GitHub repository **private**. Until its visibility is changed, assume anyone can inspect the public source and strategy logic.
- Enable GitHub two-factor authentication (prefer a passkey or authenticator; save recovery codes offline).
- Review collaborators, deploy keys, personal access tokens, GitHub Apps and active sessions; revoke anything unrecognized or unnecessary.
- Never commit broker passwords, API tokens, private keys, account identifiers, local config files, credentials, bridge secrets, or personal trading data.
- If a secret is ever committed, rotate/revoke it immediately. Removing it from the latest commit alone does not erase it from history.
- Keep backups encrypted and private. Do not place strategy exports or sensitive logs in public releases, issues, gists, or screenshots.

## Device protection
- Use a strong, unique Windows sign-in password/PIN; lock the screen when unattended.
- Use full-disk encryption (BitLocker/device encryption if supported and available). Store recovery keys separately from the laptop.
- Keep Windows, MT5, Python dependencies, browser and antivirus/Defender updated; use ESU or migrate to a supported Windows version because Windows 10 support ended in October 2025.
- Use a standard Windows account for daily work where practical; reserve administrator privileges for maintenance.
- Enable firewall, avoid unknown downloads and pirated software, and don't expose MT5 or the Python bridge to the public internet.
- Keep the bridge bound to localhost or a private authenticated network, with strong authentication, least privilege, allow-listed commands and fail-closed behavior.

## Application access and copy protection (planned, not implemented)
- Add a local owner unlock gate with secure password hashing; do not store plaintext passwords.
- Use Windows-protected credential/key storage (e.g., DPAPI or Windows Credential Manager) for local secrets; do not invent a custom encryption algorithm.
- Consider owner/device activation using cryptographic keys protected by Windows, with a revocation/recovery process. Avoid brittle hardware fingerprinting and do not promise unbreakable anti-copy protection.
- Separate strategy source, runtime configuration, secrets and logs. Never expose credentials or secret values in logs.
- Add inactivity lock, explicit logout, and a secure reset/recovery path.
- Keep Python analysis and MQL5 execution local by default; no cloud upload of trading data unless the owner explicitly opts in.

## Trading-account safeguards
- Demo-only lock until all validation and readiness gates are approved.
- Store broker credentials outside the repository; do not pass credentials in command-line arguments or chat.
- Use least-privilege access; where broker/account supports it, use separate credentials or investor-only access for monitoring and never enable withdrawal access through the AI.
- The deterministic EA risk controller must have veto authority. No AI/strategy consensus can bypass it.
- On lost/stolen device or suspected compromise: disconnect the device, revoke GitHub tokens/sessions, rotate broker and API credentials from a trusted device, contact broker if account compromise is suspected, and restore from a clean encrypted backup.

## Security implementation checklist
- [ ] Repository private and GitHub 2FA enabled
- [ ] Collaborators, tokens, sessions and deploy keys reviewed
- [ ] Secret scan and history review completed
- [ ] Windows updates/ESU or supported OS in place
- [ ] Disk encryption enabled and recovery key safely stored
- [ ] Defender, firewall, screen lock and account hardening checked
- [ ] Local owner authentication and lockout policy designed/tested
- [ ] Secrets stored with OS-backed secure storage
- [ ] Bridge localhost/private-network-only, authenticated and allow-listed
- [ ] Demo lock, fail-closed risk veto and emergency stop tested
- [ ] Backup encryption and restore drill tested

## Limitations
Security is defense in depth. Local access by a sufficiently privileged attacker can potentially extract or reverse-engineer software. Encryption, authentication, private repository access and safe account controls reduce risk but cannot guarantee that software or strategies are never copied.
