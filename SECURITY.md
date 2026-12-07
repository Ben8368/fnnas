# Security and device safety

Report security issues privately to the repository maintainer, using GitHub private vulnerability reporting if enabled. Include the affected commit, board, boot path and a minimal host-only reproduction; redact credentials, signed URLs, device IDs and private logs. Do not open a public issue with sensitive details.

Do not use build workflows for device writes. Obtain explicit authorization before following hardware installation instructions; verify the original DTBO and exact image hashes first. UEFI experiments are diagnostic and do not replace the documented ABL native path. Only use legally obtained firmware and pinned, independently verified images. No proprietary images are public CI artifacts.
