import assert from 'node:assert/strict';


const FUSO_PROMEMORIA = 'Europe/Rome';

function offsetRomaMinuti(istante) {
  const parti = new Intl.DateTimeFormat('en-US', {
    timeZone: FUSO_PROMEMORIA,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).formatToParts(istante);
  const valori = {};
  for (const parte of parti) valori[parte.type] = Number(parte.value);
  const comeUtc = Date.UTC(valori.year, valori.month - 1, valori.day, valori.hour, valori.minute, valori.second);
  return Math.round((comeUtc - istante.getTime()) / 60000);
}

function istanteRoma(anno, mese, giorno, ore, minuti) {
  const ipotesi = Date.UTC(anno, mese - 1, giorno, ore, minuti);
  const offsetIniziale = offsetRomaMinuti(new Date(ipotesi));
  const tentativo = ipotesi - offsetIniziale * 60000;
  const offsetEffettivo = offsetRomaMinuti(new Date(tentativo));
  return new Date(ipotesi - offsetEffettivo * 60000);
}

function prossimoDaily(ricorrenza, istante = new Date()) {
  const corrispondenza = /^daily@(\d{2}):(\d{2})$/.exec(ricorrenza || '');
  if (!corrispondenza) throw new Error('ricorrenza non valida: ' + ricorrenza);
  const ore = Number(corrispondenza[1]);
  const minuti = Number(corrispondenza[2]);
  if (ore > 23 || minuti > 59) throw new Error('orario non valido: ' + ricorrenza);
  const parti = new Intl.DateTimeFormat('en-US', {
    timeZone: FUSO_PROMEMORIA,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(istante);
  const valori = {};
  for (const parte of parti) valori[parte.type] = Number(parte.value);
  const domaniUtc = new Date(Date.UTC(valori.year, valori.month - 1, valori.day + 1));
  const destinazione = istanteRoma(
    domaniUtc.getUTCFullYear(),
    domaniUtc.getUTCMonth() + 1,
    domaniUtc.getUTCDate(),
    ore,
    minuti,
  );
  return destinazione.toISOString().slice(0, 19).replace('T', ' ');
}

const casi = [
  { nome: '16/12/2026 07:30 Roma (CET)', ora: '2026-12-15T12:00:00+01:00', ricorrenza: 'daily@07:30', atteso: '2026-12-16 06:30:00' },
  { nome: '29/03/2027 07:30 Roma (CEST)', ora: '2027-03-28T12:00:00+02:00', ricorrenza: 'daily@07:30', atteso: '2027-03-29 05:30:00' },
  { nome: '31/10/2027 07:30 Roma (CET dopo fine ora legale)', ora: '2027-10-30T12:00:00+02:00', ricorrenza: 'daily@07:30', atteso: '2027-10-31 06:30:00' },
];

for (const caso of casi) {
  const ottenuto = prossimoDaily(caso.ricorrenza, new Date(caso.ora));
  assert.equal(ottenuto, caso.atteso, caso.nome);
  console.log('OK', caso.nome, '->', ottenuto, 'UTC');
}
console.log('Test superati:', casi.length, '/', casi.length);
