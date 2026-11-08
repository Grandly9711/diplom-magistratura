package observation

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"slices"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/outcomekms"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
)

// SignConfig combines public frozen-proof bootstrap with a separate OpenBao
// mTLS identity/token and immutable key/version. Provisioning must restrict the
// token to this key's read/sign API. No private outcome key, ambient credential
// discovery or endpoint from a payload is accepted.
type SignConfig struct {
	Freeze FreezeConfig
	KMS    struct {
		Endpoint, ServerID, Mount, Key, TokenFile string
		Version                                   int64
		TLS                                       securetls.Options
	}
}

// SignService builds one marker-backed signer. Caller closes its DB connection.
// This constructor performs no provider contact; malformed public/secret config
// fails before KMS, and all actual trust/proof checks run at the signing use site.
func SignService(ctx context.Context, configPath, requestPath string) (*signing.Service, signing.Expected, func(), error) {
	var cfg SignConfig
	b, err := boundedFile(configPath, 65536)
	if err != nil || strictjson.Decode(b, &cfg, 65536) != nil {
		return nil, signing.Expected{}, nil, errConfig
	}
	b, err = boundedFile(requestPath, 3<<20)
	var e signing.Expected
	if err != nil || strictjson.Decode(b, &e, 3<<20) != nil {
		return nil, signing.Expected{}, nil, errConfig
	}
	e.Outcome.Context.Intent.Template = slices.Clone(e.Outcome.Work.Template)
	stat, err := os.Stat(cfg.KMS.TokenFile)
	if err != nil || stat.Mode().Perm()&0077 != 0 {
		return nil, signing.Expected{}, nil, errConfig
	}
	token, err := boundedFile(cfg.KMS.TokenFile, 4096)
	if err != nil {
		return nil, signing.Expected{}, nil, errConfig
	}
	tls, err := securetls.New(cfg.KMS.TLS)
	if err != nil {
		return nil, signing.Expected{}, nil, errConfig
	}
	kms, err := outcomekms.New(outcomekms.Options{Endpoint: cfg.KMS.Endpoint, ServerID: cfg.KMS.ServerID, Mount: cfg.KMS.Mount, Key: cfg.KMS.Key, Version: cfg.KMS.Version, TLS: tls, Token: token})
	if err != nil {
		return nil, signing.Expected{}, nil, err
	}
	store, checks, close, err := openFrozen(ctx, cfg.Freeze)
	if err != nil {
		return nil, signing.Expected{}, nil, err
	}
	service, err := signing.New(store, checks, outcomecrypto.Verifier{}, kms, cfg.Freeze.Authority.Anchor.AuthorityID)
	if err != nil {
		close()
		return nil, signing.Expected{}, nil, err
	}
	return service, e, close, nil
}

// RunSign emits an actual verified envelope only after its acceptance COMMIT.
// Error/uncertain marker or acceptance COMMIT emits nothing and never retries a
// provider request. The caller must separately verify any external CI outcome.
func RunSign(ctx context.Context, configPath, requestPath string, output io.Writer) error {
	s, e, close, err := SignService(ctx, configPath, requestPath)
	if err != nil {
		return err
	}
	defer close()
	result, err := s.Sign(ctx, e)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(result)
}
