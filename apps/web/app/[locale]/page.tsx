import type { Locale } from "@kitchen/i18n";
import { useTranslations } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { use } from "react";
import { Link } from "../../i18n/navigation";

interface HomePageProps {
  params: Promise<{ locale: Locale }>;
}

export default function HomePage({ params }: HomePageProps) {
  const { locale } = use(params);
  setRequestLocale(locale);
  const t = useTranslations("HomePage");
  const otherLocale: Locale = locale === "fr" ? "en" : "fr";

  return (
    <main>
      <h1>{t("productName")}</h1>
      <Link href="/" locale={otherLocale}>
        {t("switchLocale")}
      </Link>
    </main>
  );
}
