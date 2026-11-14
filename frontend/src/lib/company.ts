/** Company details printed on invoices. Set bank, mpesa and kraPin to show them. */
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
  bank: null as { bankName: string; accountName: string; accountNumber: string; branch?: string } | null,
  mpesa: null as { kind: "Paybill" | "Till"; number: string; accountName?: string } | null,
};
