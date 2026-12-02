# Certificados de la CA de Amazon RDS

`rds-global-bundle.pem` reúne las CA públicas de RDS de todas las regiones (114 certificados, no son secretos).
La API los usa para verificar el certificado del servidor de RDS (`sslmode=verify-full`,
`sslrootcert=/app/certs/rds-global-bundle.pem`); el `Dockerfile` los copia a `/app/certs`.

- Origen: https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
- Descargado: 2026-12-02
- SHA-256: `90a6f1a7978a1b1b096dca6c57511ca48d3b8cf052f8e704baf358f34ea2f21b`

Para renovarlo: vuelva a descargar el archivo de la URL de origen, y actualice la fecha y el SHA-256 de este README
(`sha256sum certs/rds-global-bundle.pem`).
