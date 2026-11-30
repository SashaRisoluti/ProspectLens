import { getRequestConfig } from "next-intl/server";

// Una sola lingua per ora: tutti i testi stanno in messages/it.json.
export default getRequestConfig(async () => ({
  locale: "it",
  messages: (await import("../../messages/it.json")).default,
}));
