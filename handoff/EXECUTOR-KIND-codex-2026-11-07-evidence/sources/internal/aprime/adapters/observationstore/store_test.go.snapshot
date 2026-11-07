package observationstore

import (
	"crypto/tls"
	"crypto/x509"
	"os"
	"strings"
	"testing"
)

// Environment poisoning must not select files, endpoints, credentials, runtime
// parameters or fallback transports before the explicitly pinned connection.
func TestExplicitConnectionRejectsAmbientAuthority(t *testing.T) {
	for key, value := range map[string]string{"PGHOST": "attacker.invalid", "PGPORT": "bad", "PGUSER": "attacker", "PGDATABASE": "attacker", "PGPASSWORD": "attacker", "PGSERVICE": "attacker", "PGSERVICEFILE": "/must-not-open", "PGPASSFILE": "/must-not-open", "PGSSLMODE": "invalid", "PGSSLCERT": "/must-not-open", "PGSSLKEY": "/must-not-open", "PGSSLROOTCERT": "/must-not-open", "PGCONNECT_TIMEOUT": "bad", "PGTARGETSESSIONATTRS": "bad", "PGOPTIONS": "-c search_path=attacker", "PGMINPROTOCOLVERSION": "bad", "PGMAXPROTOCOLVERSION": "bad", "PGSSLNEGOTIATION": "bad", "PGREQUIREAUTH": "bad"} {
		t.Setenv(key, value)
	}

	identity := &tls.Config{MinVersion: tls.VersionTLS13, ServerName: "db.fixture.test", RootCAs: x509.NewCertPool(), Certificates: []tls.Certificate{{}}, VerifyConnection: func(tls.ConnectionState) error { return nil }}
	options := Options{Address: "127.0.0.1", Port: 5432, User: "witness", Database: "owned", TLS: identity}
	if _, err := configuration(options); err == nil {
		t.Fatal("ambient PG* inputs not refused before parsing")
	}
	for _, entry := range os.Environ() {
		key, _, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(key, "PG") {
			t.Setenv(key, "")
		}
	}
	cfg, err := configuration(options)
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Host != "127.0.0.1" || cfg.Port != 5432 || cfg.User != "witness" || cfg.Database != "owned" || cfg.Password != "" || cfg.Fallbacks != nil || cfg.TLSConfig == nil || cfg.TLSConfig.InsecureSkipVerify || cfg.RuntimeParams["search_path"] != "pg_catalog,pg_temp" || cfg.RuntimeParams["options"] != "" {
		t.Fatal("ambient connection input survived")
	}
	for _, bad := range []Options{{Address: "attacker.invalid", Port: 5432, User: "witness", Database: "owned", TLS: identity}, {Address: "127.0.0.1", Port: 5432, User: "witness", Database: "owned"}} {
		if _, err := configuration(bad); err == nil {
			t.Fatal("missing explicit authority accepted")
		}
	}
}
