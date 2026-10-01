"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { createSalesOrder, updateQuotationStatus } from "@/lib/sales-api";
import { Quotation } from "@/lib/types";

export function AcceptQuotationButton({
  quotation,
  clientId,
}: {
  quotation: Quotation;
  clientId: number;
}) {
  const router = useRouter();
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: async () => {
      await updateQuotationStatus(quotation.id, "accepted");
      return createSalesOrder({
        quotation: quotation.id,
        client: clientId,
        order_date: new Date().toISOString().slice(0, 10),
      });
    },
    onSuccess: (order) => {
      router.push("/dashboard/sales-orders");
    },
    onError: () => setError("Failed to create sales order."),
  });

  if (quotation.status !== "draft" && quotation.status !== "sent") {
    return null;
  }

  return (
    <div className="mt-2">
      <button
        onClick={() => mutation.mutate()}
        disabled={mutation.isPending}
        className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50"
      >
        {mutation.isPending ? "Processing..." : "Accept & Create Sales Order"}
      </button>
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  );
}