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

  const acceptAndCreate = useMutation({
    mutationFn: async () => {
      await updateQuotationStatus(quotation.id, "accepted");
      return createSalesOrder({
        quotation: quotation.id,
        client: clientId,
        order_date: new Date().toISOString().slice(0, 10),
      });
    },
    onSuccess: () => router.push("/dashboard/sales-orders"),
    onError: (err: any) => {
      if (err?.response?.status === 400) {
        setError("A sales order already exists for this quotation.");
      } else {
        setError("Failed to create sales order.");
      }
    },
  });

  const createOnly = useMutation({
    mutationFn: () =>
      createSalesOrder({
        quotation: quotation.id,
        client: clientId,
        order_date: new Date().toISOString().slice(0, 10),
      }),
    onSuccess: () => router.push("/dashboard/sales-orders"),
    onError: (err: any) => {
      if (err?.response?.status === 400) {
        setError("A sales order already exists for this quotation.");
      } else {
        setError("Failed to create sales order.");
      }
    },
  });

  if (quotation.status === "draft" || quotation.status === "sent") {
    return (
      <div className="mt-2">
        <button
          onClick={() => acceptAndCreate.mutate()}
          disabled={acceptAndCreate.isPending}
          className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50"
        >
          {acceptAndCreate.isPending ? "Processing..." : "Accept & Create Sales Order"}
        </button>
        {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
      </div>
    );
  }

  if (quotation.status === "accepted") {
    return (
      <div className="mt-2">
        <button
          onClick={() => createOnly.mutate()}
          disabled={createOnly.isPending}
          className="rounded-md border border-gray-300 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-100 disabled:opacity-50"
        >
          {createOnly.isPending ? "Processing..." : "Create Sales Order"}
        </button>
        {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
      </div>
    );
  }

  return null;
}