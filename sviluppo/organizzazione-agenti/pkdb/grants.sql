-- Grant per pk_agenti. Le password NON sono qui: i segnaposto vanno sostituiti al momento dell'applicazione.
-- Segnaposto: __PASS_N8N__ (n8n), __PASS_LEOBOX__ (leobox).

-- n8n: scrittura limitata alle tabelle operative, lettura di run_log
CREATE USER IF NOT EXISTS 'n8n_agenti_w'@'100.68.218.73' IDENTIFIED BY '__PASS_N8N__';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.promemoria TO 'n8n_agenti_w'@'100.68.218.73';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.coda_uscita TO 'n8n_agenti_w'@'100.68.218.73';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.ricevute TO 'n8n_agenti_w'@'100.68.218.73';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.pratiche TO 'n8n_agenti_w'@'100.68.218.73';
GRANT SELECT ON pk_agenti.run_log TO 'n8n_agenti_w'@'100.68.218.73';

-- leobox: SELECT, INSERT, UPDATE tabella per tabella su tutte le 6 tabelle (niente DELETE, niente *.*)
CREATE USER IF NOT EXISTS 'leobox_agenti_w'@'100.71.178.53' IDENTIFIED BY '__PASS_LEOBOX__';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.promemoria TO 'leobox_agenti_w'@'100.71.178.53';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.coda_uscita TO 'leobox_agenti_w'@'100.71.178.53';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.ricevute TO 'leobox_agenti_w'@'100.71.178.53';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.run_log TO 'leobox_agenti_w'@'100.71.178.53';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.pratiche TO 'leobox_agenti_w'@'100.71.178.53';
GRANT SELECT, INSERT, UPDATE ON pk_agenti.filtro_scarti TO 'leobox_agenti_w'@'100.71.178.53';

FLUSH PRIVILEGES;
