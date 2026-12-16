-- pk_agenti: schema del database degli agenti (MariaDB 10.11, utf8mb4, InnoDB)

CREATE DATABASE IF NOT EXISTS pk_agenti CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE pk_agenti;

-- Promemoria per gli agenti (one-shot o ricorrenti daily@HH:MM)
CREATE TABLE IF NOT EXISTS promemoria (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  owner_agent_id CHAR(36) NOT NULL,
  ticket VARCHAR(20) NULL,
  titolo VARCHAR(200) NOT NULL,
  brief MEDIUMTEXT NOT NULL,
  quando DATETIME NOT NULL COMMENT 'UTC',
  finestra_s INT UNSIGNED NOT NULL DEFAULT 900,
  ricorrenza VARCHAR(20) NOT NULL DEFAULT 'none' COMMENT "'none' oppure 'daily@HH:MM'",
  fuso VARCHAR(40) NOT NULL DEFAULT 'Europe/Rome',
  canale VARCHAR(100) NULL,
  permessi_json TEXT NULL,
  h_dedup CHAR(64) NOT NULL,
  stato ENUM('attivo','svegliato','fatto','annullato','scaduto') NOT NULL DEFAULT 'attivo',
  ultimo_scatto DATETIME NULL,
  scatti INT UNSIGNED NOT NULL DEFAULT 0,
  ultimo_errore VARCHAR(300) NULL,
  tentato_at DATETIME NULL COMMENT 'UTC, anti-doppione schedulatore (finestra 3 min)',
  creato_da VARCHAR(100) NULL,
  creato_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  aggiornato_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_promemoria_h_dedup (h_dedup),
  KEY idx_promemoria_stato_quando (stato, quando),
  KEY idx_promemoria_owner (owner_agent_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Coda messaggi in uscita verso Telegram
CREATE TABLE IF NOT EXISTS coda_uscita (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  agente VARCHAR(100) NOT NULL,
  agent_id CHAR(36) NULL,
  ticket VARCHAR(20) NULL,
  chat_id BIGINT NOT NULL,
  thread_id BIGINT NULL,
  testo MEDIUMTEXT NOT NULL,
  testo_html MEDIUMTEXT NULL,
  priorita ENUM('urgente','normale') NOT NULL DEFAULT 'normale',
  motivo VARCHAR(300) NULL,
  h CHAR(64) NOT NULL,
  stato ENUM('in_coda','in_invio','inviato','errore','scartato') NOT NULL DEFAULT 'in_coda',
  tentativi INT UNSIGNED NOT NULL DEFAULT 0,
  lotto CHAR(36) NULL,
  preso_at DATETIME NULL,
  errore VARCHAR(500) NULL,
  creato_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  inviato_at DATETIME NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_coda_uscita_h (h),
  KEY idx_coda_uscita_stato (stato, priorita, creato_at),
  KEY idx_coda_lotto (lotto)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Ricevute di invio (una per tentativo andato a buon fine o fallito)
CREATE TABLE IF NOT EXISTS ricevute (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  coda_id BIGINT UNSIGNED NOT NULL,
  agente VARCHAR(100) NOT NULL,
  ticket VARCHAR(20) NULL,
  motivo VARCHAR(300) NULL,
  priorita VARCHAR(10) NOT NULL,
  esito VARCHAR(20) NOT NULL,
  telegram_message_id BIGINT NULL,
  at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_ricevute_coda (coda_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Log delle run degli agenti (caricato da fuori, sola lettura per n8n)
CREATE TABLE IF NOT EXISTS run_log (
  run_id CHAR(36) NOT NULL,
  agent_id CHAR(36) NOT NULL,
  agente VARCHAR(100) NULL,
  ticket VARCHAR(20) NULL,
  source VARCHAR(60) NULL,
  reason VARCHAR(120) NULL,
  parent_run CHAR(36) NULL,
  ruolo VARCHAR(100) NULL,
  stato VARCHAR(30) NULL,
  token_in BIGINT NULL,
  token_out BIGINT NULL,
  token_cache BIGINT NULL,
  costo_cent INT NULL,
  iniziato_at DATETIME NULL,
  finito_at DATETIME NULL,
  scartato_filtro TINYINT(1) NOT NULL DEFAULT 0,
  caricato_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (run_id),
  KEY idx_run_log_agent (agent_id, iniziato_at),
  KEY idx_run_log_source (source),
  KEY idx_run_log_ticket (ticket)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Pratiche (un ticket KRE-N per riga)
CREATE TABLE IF NOT EXISTS pratiche (
  ticket VARCHAR(20) NOT NULL,
  titolare_agent_id CHAR(36) NOT NULL,
  titolare VARCHAR(100) NULL,
  stato ENUM('aperta','in_attesa','chiusa') NOT NULL DEFAULT 'aperta',
  fatto MEDIUMTEXT NULL,
  decisioni MEDIUMTEXT NULL,
  resta MEDIUMTEXT NULL,
  aperta_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  ultimo_esito_at DATETIME NULL,
  segnalata_at DATETIME NULL,
  aggiornato_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (ticket),
  KEY idx_pratiche_stato (stato, ultimo_esito_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Scarti del filtro di run (audit dei motivi di scarto)
CREATE TABLE IF NOT EXISTS filtro_scarti (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  agent_id CHAR(36) NOT NULL,
  ticket VARCHAR(20) NULL,
  reason VARCHAR(120) NULL,
  motivo_scarto VARCHAR(200) NOT NULL,
  at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_filtro_scarti_at (at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
