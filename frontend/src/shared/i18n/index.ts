import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import koCommon from "../../locales/ko/common.json";
import enCommon from "../../locales/en/common.json";

// 언어를 더하려면 locales/<언어>/ 폴더를 만들고 아래 resources 에 한 줄 더한다.
export const resources = {
  ko: { common: koCommon },
  en: { common: enCommon },
} as const;

void i18n.use(initReactI18next).init({
  resources,
  lng: "ko",
  fallbackLng: "ko", // 빠진 문구는 한국어를 보여 준다
  defaultNS: "common",
  interpolation: { escapeValue: false },
});

export default i18n;
