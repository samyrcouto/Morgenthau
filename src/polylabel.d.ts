declare module "polylabel" {
  export default function polylabel(polygon: number[][][], precision?: number): number[] & { distance: number };
}
