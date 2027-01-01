import { ChangeDetectorRef, Component, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

interface Product {
  id: string;
  title: string;
  brand: string;
  rental_price_per_day: number;
  security_deposit: number;
  average_rating: number;
  images: string[];
  condition: string;
  status: string;
  category_name: string;
}

interface Category {
  id: string;
  name: string;
  description: string;
}

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './home.html',
  styleUrls: ['./home.css']
})
export class Home implements OnInit, OnDestroy {

  private apiUrl = environment.apiUrl;

  trendingProducts: Product[] = [];
  categories: Category[] = [];
  isLoadingProducts = true;
  isLoadingCategories = true;

  // Hero signature interaction: a pill-shaped viewport between "RENT" and
  // "RETURN" that opens on load, then cross-fades through real product
  // photos -- no stock footage, just the catalogue's own images.
  heroOpened = false;
  heroImageIndex = 0;
  private heroInterval?: ReturnType<typeof setInterval>;
  private readonly prefersReducedMotion =
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

  // Category nav items matching the design
  categoryNav = [
    { label: 'Home',     path: '/' },
    { label: 'Wedding',  path: '/browse?category=Wedding' },
    { label: 'Drones',   path: '/browse?category=Drones' },
    { label: 'Tools',    path: '/browse?category=Tools' },
    { label: 'Camping',  path: '/browse?category=Camping' },
    { label: 'Audio',    path: '/browse?category=Audio' },
    { label: 'Import',   path: '/import' }
  ];

  constructor(private http: HttpClient, private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.loadTrendingProducts();
    this.loadCategories();

    if (this.prefersReducedMotion) {
      this.heroOpened = true;
    } else {
      setTimeout(() => {
        this.heroOpened = true;
        this.cdr.detectChanges();
      }, 200);
    }
  }

  ngOnDestroy() {
    if (this.heroInterval) clearInterval(this.heroInterval);
  }

  loadTrendingProducts() {
    this.http.get<any>(`${this.apiUrl}/products/?limit=4`).subscribe({
      next: (res) => {
        this.trendingProducts = res.data || [];
        this.isLoadingProducts = false;
        this.cdr.detectChanges();
        this.startHeroCarousel();
      },
      error: () => {
        this.isLoadingProducts = false;
        this.cdr.detectChanges();
      }
    });
  }

  private startHeroCarousel() {
    if (this.prefersReducedMotion || this.trendingProducts.length < 2) return;
    this.heroInterval = setInterval(() => {
      this.heroImageIndex = (this.heroImageIndex + 1) % this.trendingProducts.length;
      this.cdr.detectChanges();
    }, 2800);
  }

  loadCategories() {
    this.http.get<any>(`${this.apiUrl}/products/categories`).subscribe({
      next: (res) => {
        this.categories = res.data || [];
        this.isLoadingCategories = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.isLoadingCategories = false;
        this.cdr.detectChanges();
      }
    });
  }

  getProductImage(product: Product): string {
    if (!product.images || product.images.length === 0) {
      return 'assets/images/placeholder.jpg';
    }
    const originalUrl = product.images[0];
    if (originalUrl.includes('unsplash.com')) {
      return `${originalUrl}?auto=format&fit=crop&w=500&q=80`;
    }
    return originalUrl;
  }

  formatPrice(price: number): string {
    return '৳' + price.toLocaleString('en-BD');
  }

  getStars(rating: number): number[] {
    return Array(5).fill(0).map((_, i) => i + 1);
  }

  getConditionColor(condition: string): string {
    // Hierarchy via opacity, not a new hue per state (craft rule) -- only
    // "damaged" breaks the monochrome, since that's a real warning, not taste.
    const map: Record<string, string> = {
      'new':       'text-rentora-text bg-white/10',
      'excellent': 'text-rentora-text bg-white/10',
      'good':      'text-rentora-muted bg-white/5',
      'fair':      'text-rentora-muted bg-white/5',
      'damaged':   'text-red-400 bg-red-400/10'
    };
    return map[condition] || 'text-rentora-muted bg-white/5';
  }
}