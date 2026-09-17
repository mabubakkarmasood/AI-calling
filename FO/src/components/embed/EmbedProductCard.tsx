import { ExternalLink, ShoppingBag, X } from 'lucide-react';
import { useEffect } from 'react';
import { ProductVariantDisplay } from './ProductVariantDisplay';

export interface EmbedProduct {
  id: string;
  name: string;
  description: string | null;
  image_url: string | null;
  price: number | null;
  discount_price: number | null;
  currency: string;
  category?: string | null;
  color?: string | null;
  color_hex?: string | null;
  size?: string | null;
  cup_size?: string | null;
  store_url?: string | null;
  buy_now_label?: string | null;
}

/** Text variant line (WhatsApp / fallback). Includes color name. */
export function formatEmbedVariant(
  color?: string | null,
  size?: string | null,
  cupSize?: string | null,
): string | null {
  const parts = [color?.trim(), size?.trim(), cupSize?.trim()].filter(Boolean) as string[];
  return parts.length ? parts.join(' · ') : null;
}

export function normalizeEmbedProduct(raw: Record<string, unknown>): EmbedProduct {
  const priceRaw = raw.price;
  let price: number | null = null;
  if (typeof priceRaw === 'number' && !Number.isNaN(priceRaw)) {
    price = priceRaw;
  } else if (priceRaw != null && priceRaw !== '') {
    const n = Number(priceRaw);
    if (!Number.isNaN(n)) price = n;
  }
  const discountRaw = raw.discount_price;
  let discount_price: number | null = null;
  if (typeof discountRaw === 'number' && !Number.isNaN(discountRaw)) {
    discount_price = discountRaw;
  } else if (discountRaw != null && discountRaw !== '') {
    const n = Number(discountRaw);
    if (!Number.isNaN(n)) discount_price = n;
  }
  return {
    id: String(raw.id ?? ''),
    name: String(raw.name ?? 'Product'),
    description: raw.description != null && String(raw.description).trim() ? String(raw.description) : null,
    image_url: raw.image_url != null && String(raw.image_url).trim() ? String(raw.image_url) : null,
    price,
    discount_price,
    currency: String(raw.currency ?? 'USD'),
    color: raw.color != null && String(raw.color).trim() ? String(raw.color) : null,
    color_hex: raw.color_hex != null && String(raw.color_hex).trim() ? String(raw.color_hex) : null,
    size: raw.size != null && String(raw.size).trim() ? String(raw.size) : null,
    cup_size: raw.cup_size != null && String(raw.cup_size).trim() ? String(raw.cup_size) : null,
    store_url: raw.store_url != null && String(raw.store_url).trim() ? String(raw.store_url) : null,
    buy_now_label: raw.buy_now_label != null ? String(raw.buy_now_label) : null,
  };
}

function hasBuyNow(product: EmbedProduct): boolean {
  return Boolean(product.buy_now_label) && Boolean(product.store_url);
}

function BuyNowButton({
  product,
  primaryColor,
  label,
  className,
  iconClassName = 'w-3.5 h-3.5',
}: {
  product: EmbedProduct;
  primaryColor: string;
  label: string;
  className: string;
  iconClassName?: string;
}) {
  if (!hasBuyNow(product) || !product.store_url) {
    return null;
  }

  return (
    <a
      href={product.store_url}
      target="_blank"
      rel="noopener noreferrer"
      className={`${className} text-white flex items-center justify-center gap-1.5 no-underline hover:opacity-90`}
      style={{ backgroundColor: primaryColor }}
    >
      <ExternalLink className={iconClassName} />
      {label}
    </a>
  );
}

function formatPrice(price: number | null, currency: string): string | null {
  if (price == null) return null;
  const code = (currency || 'USD').toUpperCase();
  try {
    return new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency: code,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(price);
  } catch {
    return `${code} ${price.toFixed(2)}`;
  }
}

function hasSalePrice(product: EmbedProduct): boolean {
  return (
    product.discount_price != null &&
    product.price != null &&
    product.discount_price > 0 &&
    product.discount_price < product.price
  );
}

function ProductPriceDisplay({
  product,
  primaryColor,
  className = '',
  saleClassName = 'text-lg',
  regularClassName = 'text-lg',
}: {
  product: EmbedProduct;
  primaryColor?: string;
  className?: string;
  saleClassName?: string;
  regularClassName?: string;
}) {
  const currency = product.currency || 'USD';
  if (hasSalePrice(product)) {
    const listLabel = formatPrice(product.price, currency);
    const saleLabel = formatPrice(product.discount_price, currency);
    if (!listLabel || !saleLabel) return null;
    return (
      <p className={`flex flex-wrap items-baseline gap-2 tabular-nums ${className}`}>
        <span className={`${regularClassName} font-medium text-red-500 line-through`}>{listLabel}</span>
        <span className={`${saleClassName} font-bold text-slate-900 dark:text-slate-100`}>{saleLabel}</span>
      </p>
    );
  }
  const priceLabel = formatPrice(product.price, currency);
  if (!priceLabel) return null;
  return (
    <p
      className={`font-bold tabular-nums ${regularClassName} ${className}`}
      style={primaryColor ? { color: primaryColor } : undefined}
    >
      {priceLabel}
    </p>
  );
}

function ProductImage({ product, className }: { product: EmbedProduct; className?: string }) {
  if (product.image_url) {
    return (
      <img
        src={product.image_url}
        alt={product.name}
        className={className}
        onError={(e) => {
          (e.target as HTMLImageElement).style.display = 'none';
        }}
      />
    );
  }
  return (
    <div className={`flex items-center justify-center bg-gray-100 dark:bg-gray-700 ${className || ''}`}>
      <ShoppingBag className="w-10 h-10 text-gray-400" />
    </div>
  );
}

function ProductDetailModal({
  product,
  primaryColor,
  onClose,
}: {
  product: EmbedProduct;
  primaryColor: string;
  onClose: () => void;
}) {
  const buyNowLabel = product.buy_now_label || 'Buy now';
  const showBuyNow = hasBuyNow(product);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div
      className="absolute inset-0 z-50 flex items-end sm:items-center justify-center p-3 bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-label={product.name}
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm max-h-[85%] flex flex-col rounded-xl bg-white dark:bg-gray-900 shadow-xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="relative flex-shrink-0">
          <ProductImage product={product} className="w-full h-48 object-cover" />
          <button
            type="button"
            onClick={onClose}
            className="absolute top-2 right-2 w-8 h-8 rounded-full bg-white/90 dark:bg-gray-800/90 flex items-center justify-center shadow"
            aria-label="Close"
          >
            <X className="w-4 h-4 text-gray-700 dark:text-gray-200" />
          </button>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto px-4 py-3">
          <h3 className="text-base font-bold text-slate-800 dark:text-slate-100 leading-snug">{product.name}</h3>
          <ProductVariantDisplay product={product} className="text-sm text-gray-500 dark:text-gray-400 mt-1" />
          <ProductPriceDisplay product={product} primaryColor={primaryColor} className="mt-2" saleClassName="text-xl" regularClassName="text-xl" />
          <span className="inline-block mt-2 px-2.5 py-0.5 rounded text-xs font-medium bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300">
            In Stock
          </span>
          {product.description && (
            <div className="mt-4">
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200 mb-1">Description</p>
              <p className="text-sm text-gray-600 dark:text-gray-400 whitespace-pre-wrap leading-relaxed">
                {product.description}
              </p>
            </div>
          )}
        </div>

        <div className="flex-shrink-0 flex gap-2 p-3 border-t border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900">
          {product.store_url && !showBuyNow ? (
            <a
              href={product.store_url}
              target="_blank"
              rel="noopener noreferrer"
              className="w-full py-2.5 px-3 text-center text-sm font-medium rounded-lg bg-gray-100 hover:bg-gray-200 dark:bg-gray-800 dark:hover:bg-gray-700 text-slate-700 dark:text-slate-200 no-underline"
            >
              View on Website
            </a>
          ) : null}
          <BuyNowButton
            product={product}
            primaryColor={primaryColor}
            label={buyNowLabel}
            className={`py-2.5 px-3 text-center text-sm font-semibold rounded-lg ${showBuyNow ? 'flex-1 w-full' : ''}`}
            iconClassName="w-4 h-4"
          />
        </div>
      </div>
    </div>
  );
}

export function EmbedProductCard({
  product,
  primaryColor,
  className = '',
  onViewDetails,
}: {
  product: EmbedProduct;
  primaryColor: string;
  className?: string;
  onViewDetails: (product: EmbedProduct) => void;
}) {
  const buyNowLabel = product.buy_now_label || 'Buy now';
  const showBuyNow = hasBuyNow(product);

  return (
    <div
      className={`rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 overflow-hidden ${className}`}
    >
      <ProductImage product={product} className="w-full h-36 object-cover" />
      <div className="p-3">
        <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100 leading-snug line-clamp-2">{product.name}</h4>
        <ProductVariantDisplay product={product} />
        {product.description && (
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 line-clamp-2 leading-relaxed">{product.description}</p>
        )}
        <ProductPriceDisplay product={product} primaryColor={primaryColor} className="mt-2" />
        <span className="inline-block mt-2 px-2 py-0.5 rounded text-[10px] font-medium bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300">
          In Stock
        </span>
        <div className="flex gap-2 mt-3">
          <button
            type="button"
            onClick={() => onViewDetails(product)}
            className={`py-2 text-xs font-medium rounded-md bg-gray-100 hover:bg-gray-200 dark:bg-gray-700 dark:hover:bg-gray-600 text-slate-700 dark:text-slate-200 ${
              showBuyNow ? 'flex-1' : 'w-full'
            }`}
          >
            View Details
          </button>
          <BuyNowButton
            product={product}
            primaryColor={primaryColor}
            label={buyNowLabel}
            className="flex-1 py-2 text-xs font-semibold rounded-md"
          />
        </div>
      </div>
    </div>
  );
}

export { ProductDetailModal };
