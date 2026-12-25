package core

import (
	"fmt"
	"log"
	"mime"
	"net"
	"net/mail"
	"net/smtp"
	"strings"
	"time"
)

// cleanEmail accepts a bare address only, which also blocks header injection.
func cleanEmail(s string) (string, bool) {
	s = strings.TrimSpace(s)
	p, err := mail.ParseAddress(s)
	return s, err == nil && p.Address == s && len(s) <= 254
}

// smtpSend uses STARTTLS when the server offers it (port 587). net/smtp
// refuses to send the password over an unencrypted connection.
func (a *App) smtpSend(to, subject, body string) error {
	c := a.Config.SMTP
	if c.Host == "" {
		log.Printf("no SMTP_HOST, mail not sent\nTo: %s\nSubject: %s\n\n%s", to, subject, body)
		return nil
	}
	from, err := mail.ParseAddress(c.From)
	if err != nil {
		return fmt.Errorf("SMTP_FROM: %w", err)
	}
	var auth smtp.Auth
	if c.User != "" {
		auth = smtp.PlainAuth("", c.User, c.Pass, c.Host)
	}
	msg := "From: " + from.String() + "\r\nTo: <" + to + ">\r\nSubject: " + mime.QEncoding.Encode("utf-8", subject) +
		"\r\nDate: " + time.Now().Format(time.RFC1123Z) +
		"\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n" + strings.ReplaceAll(body, "\n", "\r\n")
	return smtp.SendMail(net.JoinHostPort(c.Host, c.Port), auth, from.Address, []string{to}, []byte(msg))
}
