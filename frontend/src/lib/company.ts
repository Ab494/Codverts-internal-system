/** Company details printed on invoices. */

export interface BankDetails {
  bankName: string;
  accountName: string;
  accountNumber: string;
  branch?: string;
}

export interface MpesaDetails {
  kind: "Paybill" | "Till";
  number: string;
  accountName?: string;
}

// Development builds show obvious sample payment details so the layout can be reviewed.
// Production shows nothing until real details replace the two lines below.
const SAMPLE = process.env.NODE_ENV !== "production";

export const COMPANY = {
  name: "Codverts Systems",
  email: "info@codverts.co.ke",
  website: "www.codverts.co.ke",
  phones: ["+254 720 461 079", "+254 755 461079"],
  offices: [
    { label: "Nairobi", address: "End of General Mathenge Road, Westlands, Nairobi, Kenya" },
    { label: "Eldoret", address: "Daima Towers, 19th Floor, off Uganda Road, Eldoret, Kenya" },
  ],
  kraPin: null as string | null,
  bank: (SAMPLE
    ? { bankName: "Sample Bank (test data)", accountName: "Codverts Systems", accountNumber: "0000000000", branch: "Westlands" }
    : null) as BankDetails | null,
  mpesa: (SAMPLE ? { kind: "Paybill", number: "000000" } : null) as MpesaDetails | null,
};
