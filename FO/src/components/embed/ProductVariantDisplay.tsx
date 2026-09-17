import { resolveProductColorHex, formatVariantSizeText } from '../../utils/productColor';

export interface VariantDisplayProduct {
  color?: string | null;
  color_hex?: string | null;
  size?: string | null;
  cup_size?: string | null;
}

export function ProductVariantDisplay({
  product,
  className = 'text-xs font-medium text-gray-600 dark:text-gray-300 mt-0.5',
  swatchClassName = 'inline-block w-3.5 h-3.5 rounded-full border border-gray-300 dark:border-gray-500 shrink-0',
}: {
  product: VariantDisplayProduct;
  className?: string;
  swatchClassName?: string;
}) {
  const hex = resolveProductColorHex(product.color, product.color_hex);
  const sizeText = formatVariantSizeText(product.size, product.cup_size);
  if (!hex && !sizeText) return null;

  return (
    <div className={`flex items-center gap-1.5 ${className}`}>
      {hex ? (
        <span
          className={swatchClassName}
          style={{ backgroundColor: hex }}
          title={product.color || 'Color'}
          aria-label={product.color ? `Color: ${product.color}` : 'Color swatch'}
        />
      ) : product.color?.trim() ? (
        <span className="text-gray-500 dark:text-gray-400">{product.color.trim()}</span>
      ) : null}
      {sizeText ? <span>{sizeText}</span> : null}
    </div>
  );
}
