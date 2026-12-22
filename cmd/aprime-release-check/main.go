// aprime-release-check verifies one frozen release statement against separate
// operator/intake context and key policy. It performs no network, database write,
// admission or dispatch; a recipient must recheck current policy at its use site.
package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	codec "pipeline-tool/internal/aprime/adapters/releasecrypto"
	app "pipeline-tool/internal/aprime/application/releaseauth"
)

// systemClock supplies the assessment time for the release-check command. Release
// validity is evaluated against the local UTC clock sampled by the verifier.
type systemClock struct{}

// Now returns the current UTC time for a live release check. Cancellation returns the
// context error and a zero time before a new sample is taken.
func (systemClock) Now(ctx context.Context) (time.Time, error) {
	if err := ctx.Err(); err != nil {
		return time.Time{}, err
	}
	return time.Now().UTC(), nil
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	os.Exit(run(ctx, os.Args[1:], os.Stdout, os.Stderr, systemClock{}))
}

// run is the composition boundary for explicit local files. Expected and
// Authority must come from a trusted operator/intake policy source, independently
// of this envelope. The CLI's wall clock establishes only its reported check time,
// not a DB-clock or online-revocation guarantee. Errors emit no success output.
func run(ctx context.Context, args []string, out, diagnostic io.Writer, clock app.Clock) int {
	flags := flag.NewFlagSet("aprime-release-check", flag.ContinueOnError)
	flags.SetOutput(diagnostic)
	flags.Usage = func() {
		fmt.Fprintln(diagnostic, "Использование: aprime-release-check --envelope FILE --payload FILE --payload-sha256 sha256:HEX --expected FILE --authority FILE --public-key FILE")
		flags.PrintDefaults()
	}
	envelopePath := flags.String("envelope", "", "Замороженный DSSE envelope")
	payloadPath := flags.String("payload", "", "Исходные точные байты Statement/v1")
	payloadDigest := flags.String("payload-sha256", "", "Независимо сохранённый SHA-256 payload")
	expectedPath := flags.String("expected", "", "Ожидаемый контекст из доверенного intake/policy")
	authorityPath := flags.String("authority", "", "Текущая внешняя политика release_authority")
	publicPath := flags.String("public-key", "", "Внешне закреплённый Ed25519 PUBLIC KEY PEM")
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		return 2
	}
	if flags.NArg() != 0 || *envelopePath == "" || *payloadPath == "" || *payloadDigest == "" || *expectedPath == "" || *authorityPath == "" || *publicPath == "" {
		flags.Usage()
		return 2
	}
	envelope, err := bounded(*envelopePath, app.MaxEnvelopeBytes)
	if err != nil {
		return fail(diagnostic, 2, "Файл envelope недоступен")
	}
	payload, err := bounded(*payloadPath, app.MaxPayloadBytes)
	if err != nil {
		return fail(diagnostic, 2, "Файл payload недоступен")
	}
	expectedData, err := bounded(*expectedPath, app.MaxPayloadBytes)
	if err != nil {
		return fail(diagnostic, 2, "Контекст проверки недоступен")
	}
	authorityData, err := bounded(*authorityPath, 16384)
	if err != nil {
		return fail(diagnostic, 2, "Политика ключа недоступна")
	}
	expected, err := codec.ParseExpected(expectedData)
	if err != nil {
		return fail(diagnostic, 2, "Формат ожидаемого контекста отклонён")
	}
	authority, err := codec.ParseAuthority(authorityData)
	if err != nil {
		return fail(diagnostic, 2, "Формат политики ключа отклонён")
	}
	keyData, err := bounded(*publicPath, 16384)
	if err != nil {
		return fail(diagnostic, 2, "Публичный ключ недоступен")
	}
	block, rest := pem.Decode(keyData)
	if block == nil || block.Type != "PUBLIC KEY" || len(block.Headers) != 0 || strings.TrimSpace(string(rest)) != "" {
		return fail(diagnostic, 2, "Ожидался единственный Ed25519 PUBLIC KEY PEM")
	}
	parsed, err := x509.ParsePKIXPublicKey(block.Bytes)
	if err != nil {
		return fail(diagnostic, 2, "Публичный ключ отклонён")
	}
	key, ok := parsed.(ed25519.PublicKey)
	if !ok {
		return fail(diagnostic, 2, "Требуется Ed25519 публичный ключ")
	}
	authority.PublicKey = key
	service, err := app.New(codec.Verifier{}, clock)
	if err != nil {
		return fail(diagnostic, 2, "Проверяющий компонент недоступен")
	}
	verified, err := service.Verify(ctx, app.Material{Envelope: envelope, Payload: payload, PayloadDigest: *payloadDigest}, expected, authority)
	if err != nil {
		fmt.Fprintf(diagnostic, "Release authorization не подтверждена: %v\n", err)
		return 1
	}
	claims := verified.Claims()
	result := struct {
		Profile                 string    `json:"profile"`
		Result                  string    `json:"result"`
		ControlDomainID         string    `json:"controlDomainID"`
		CanonicalizationVersion string    `json:"canonicalizationVersion"`
		CheckedAt               time.Time `json:"checkedAt"`
		NotAfter                time.Time `json:"notAfter"`
		TrustEpoch              int64     `json:"trustEpoch"`
		KeyID                   string    `json:"keyID"`
		Principal               string    `json:"principal"`
		ClientRequestID         string    `json:"clientRequestID"`
		ArtifactDigest          string    `json:"artifactDigest"`
		SpecDigest              string    `json:"specDigest"`
		PayloadDigest           string    `json:"payloadDigest"`
		EnvelopeDigest          string    `json:"envelopeDigest"`
	}{"aprime-release-check/v1", "verified", claims.ControlDomainID, claims.CanonicalizationVersion, verified.CheckedAt(), claims.NotAfter.UTC(), verified.TrustEpoch(), authority.KeyID, claims.Principal, claims.ClientRequestID, claims.ArtifactDigest, claims.SpecDigest, verified.Material().PayloadDigest, verified.EnvelopeDigest()}
	var output bytes.Buffer
	if json.NewEncoder(&output).Encode(result) != nil {
		return fail(diagnostic, 2, "Не удалось сформировать результат")
	}
	if _, err = out.Write(output.Bytes()); err != nil {
		return fail(diagnostic, 2, "Не удалось записать результат")
	}
	return 0
}
func fail(writer io.Writer, code int, message string) int { fmt.Fprintln(writer, message); return code }
func bounded(path string, limit int64) ([]byte, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	stat, err := file.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > limit {
		return nil, errors.New("bounded regular file required")
	}
	data, err := io.ReadAll(io.LimitReader(file, limit+1))
	if err != nil || int64(len(data)) > limit {
		return nil, errors.New("file bound exceeded")
	}
	return data, nil
}
