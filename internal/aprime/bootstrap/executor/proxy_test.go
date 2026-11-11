package executor

import (
	"os"
	"path/filepath"
	"testing"
)

func TestReadProxyConfigSelectsExactProfile(t *testing.T) {
	for _, test := range []struct {
		name, data   string
		ok, anchored bool
	}{
		{"v1", `{"Version":"aprime-dispatch-proxy/v1"}`, true, false},
		{"v2", `{"Version":"aprime-dispatch-proxy/v2","Anchor":{"ID":"00000000-0000-0000-0000-000000000101","Database":{"Name":"anchor"}}}`, true, true},
		{"v2 missing anchor", `{"Version":"aprime-dispatch-proxy/v2"}`, false, false},
		{"v2 null anchor", `{"Version":"aprime-dispatch-proxy/v2","Anchor":null}`, false, false},
		{"v3 with registry", `{"Version":"aprime-dispatch-proxy/v3","Anchor":{"ID":"00000000-0000-0000-0000-000000000101","Incarnation":"00000000-0000-0000-0000-000000000102","Instance":"1:16384","Continuity":{"Address":"127.0.0.1"}}}`, true, true},
		{"v3 missing registry", `{"Version":"aprime-dispatch-proxy/v3","Anchor":{"ID":"00000000-0000-0000-0000-000000000101","Incarnation":"00000000-0000-0000-0000-000000000102","Instance":"1:16384"}}`, false, false},
		{"v2 with incarnation", `{"Version":"aprime-dispatch-proxy/v2","Anchor":{"ID":"00000000-0000-0000-0000-000000000101","Incarnation":"00000000-0000-0000-0000-000000000102"}}`, false, false},
		{"v1 with anchor", `{"Version":"aprime-dispatch-proxy/v1","Anchor":{"ID":"00000000-0000-0000-0000-000000000101"}}`, false, false},
	} {
		t.Run(test.name, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "proxy.json")
			if err := os.WriteFile(path, []byte(test.data), 0o600); err != nil {
				t.Fatal(err)
			}
			_, anchor, err := readProxyConfig(path)
			if (err == nil) != test.ok || (anchor != nil) != test.anchored {
				t.Fatalf("parsed anchor=%+v err=%v", anchor, err)
			}
		})
	}
}
