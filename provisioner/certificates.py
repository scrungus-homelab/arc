"""Bootstrap a dedicated, in-memory CA and distinct ARC workspace TLS identities."""
import base64
import datetime as dt

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID as Usage, NameOID

PEM = serialization.Encoding.PEM


def bundle(namespaces, *, pairing=False, tools=False):
    now = dt.datetime.now(dt.timezone.utc)
    def cert(key, name, days):
        return (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()),critical=False)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(days=days)))
    issuer = ec.generate_private_key(ec.SECP256R1())
    ca = (cert(issuer, "ARC internal workspace transport", 400)
          .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ARC internal workspace transport")]))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(False,False,False,False,False,True,True,False,False),critical=True)
          .sign(issuer, hashes.SHA256()))
    identities = [(ns, "arc-scheduler" if ns.endswith("-controller") else "arc-transfer")
                  for ns in namespaces]
    if pairing:
        inference, = [ns for ns in namespaces if ns.endswith("-inference")]
        identities.append((inference, "arc-pairing"))
    if tools:
        controller, = [ns for ns in namespaces if ns.endswith("-controller")]
        identities.append((controller, "arc-tools"))
    for ns, name in identities:
        host = f"arc-tools.{ns}.svc" if name == "arc-tools" else name
        client = name == "arc-scheduler"
        key = ec.generate_private_key(ec.SECP256R1())
        leaf = (cert(key, name, 365).issuer_name(ca.subject)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer.public_key()),critical=False)
                .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
                .add_extension(x509.ExtendedKeyUsage([Usage.CLIENT_AUTH if client else Usage.SERVER_AUTH]),critical=True)
                .sign(issuer,hashes.SHA256()))
        leaf.verify_directly_issued_by(ca)
        def encoded(raw):
            return base64.b64encode(raw).decode()
        yield dict(apiVersion="v1",kind="Secret",type="kubernetes.io/tls",
                   metadata=dict(name=name+"-tls",namespace=ns,annotations={
                       "arc.io/expires":leaf.not_valid_after_utc.isoformat()}),
                   data={"ca.crt":encoded(ca.public_bytes(PEM)),"tls.crt":encoded(leaf.public_bytes(PEM)),
                         "tls.key":encoded(key.private_bytes(PEM,serialization.PrivateFormat.PKCS8,
                                                              serialization.NoEncryption()))})
