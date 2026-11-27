import {
  AsYouType,
  getCountries,
  getCountryCallingCode,
  parsePhoneNumberFromString,
  type CountryCode,
} from "libphonenumber-js";

export const dialCountries = getCountries();

export function formatDialInput(value: string, country: CountryCode, usOnly: boolean) {
  if (/[a-z]/i.test(value) || (value.match(/\+/g)?.length ?? 0) > 1) return null;
  const cleaned = value.replace(/[^\d+]/g, "");
  let number = cleaned.startsWith("+")
    ? cleaned
    : country === "US" && cleaned.length === 11 && cleaned.startsWith("1")
      ? `+${cleaned}`
      : `+${getCountryCallingCode(country)}${cleaned}`;
  const typer = new AsYouType();
  typer.input(number);
  const code = typer.getCallingCode();
  if (usOnly && number !== "+" && !number.startsWith("+1")) return null;
  if ((number.startsWith("+1") && number.length > 12) || number.length > 16) return null;
  if (usOnly && number === "+") number = "+1";
  const matches = code ? dialCountries.filter((item) => getCountryCallingCode(item) === code) : [];
  const preferred: Record<string, CountryCode> = { "1": "US", "7": "RU", "44": "GB", "61": "AU" };
  const selected = usOnly
    ? "US"
    : (typer.getCountry() ??
      (matches.includes(country) ? country : (preferred[code ?? ""] ?? matches[0] ?? country)));
  const national = number.startsWith("+1") ? number.slice(2) : "";
  const display = number.startsWith("+1")
    ? `+1${national ? ` (${national.slice(0, 3)}${national.length >= 3 ? ")" : ""}${national.length > 3 ? ` ${national.slice(3, 6)}` : ""}${national.length > 6 ? `-${national.slice(6, 10)}` : ""}` : ""}`
    : new AsYouType().input(number);
  return { number, country: selected, display };
}

export function validDialNumber(value: string) {
  const parsed = parsePhoneNumberFromString(value);
  return parsed?.isValid() ? parsed.number : null;
}
