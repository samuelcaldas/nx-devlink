# Security

Report a vulnerability in private: **Security > Report a vulnerability** on GitHub. Do not open a public issue for it.
Only the current `main` is supported.

Known limits of the phase 0 kit:
- TCP is not encrypted. Whoever reads the token on the network can press buttons and copy files. Use a trusted network.
- USB needs no token: any program on the PC with access to the device can use the agent.
- sphaira's FTP server is a separate program, without encryption.
