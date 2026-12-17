import 'package:flutter/material.dart';

// ---------------------------------------------------------------------------
// SchemeItem Model
// Designed for seamless dynamic integration with backend API
// ---------------------------------------------------------------------------
class SchemeItem {
  final String id;
  final String title;
  final String description;
  final String category; // e.g. Health, Agriculture, Clean Energy, Education, MSME, Housing, Social Security, Women & Child
  final String level; // Central or State
  final String? state; // e.g. "Madhya Pradesh" or "All India"
  final String matchBadge; // e.g. "95% Match", "Likely Eligible", "High Subsidy", etc.
  final Color matchBadgeBg;
  final Color matchBadgeTextColor;
  final String? imageUrl;
  final IconData iconFallback;
  final Color iconBg;
  final Color iconColor;
  final int matchPercentage; // e.g. 95
  final bool isEligible;
  final bool isOfficialListing;
  final String benefitAmount; // e.g. "₹5 Lakh", "₹6,000/year"
  final List<String> tags;
  final List<String> passedConditions;
  final List<String> failedConditions;
  final List<String> missingDocuments;
  final List<Map<String, dynamic>> missingInformation;
  final String? officialLink;
  final String? applyLink;
  final String? applicationProcess;
  final String? benefits;
  final String? eligibility;
  final String? documentsRequired;
  final List<String> applyLinks;
  final String applicationStatus;
  final bool isApplicationOpen;
  final String? explanation;

  const SchemeItem({
    required this.id,
    required this.title,
    required this.description,
    required this.category,
    required this.level,
    this.state,
    required this.matchBadge,
    required this.matchBadgeBg,
    required this.matchBadgeTextColor,
    this.imageUrl,
    required this.iconFallback,
    required this.iconBg,
    required this.iconColor,
    this.matchPercentage = 0,
    this.isEligible = false,
    this.isOfficialListing = false,
    required this.benefitAmount,
    this.tags = const [],
    this.passedConditions = const [],
    this.failedConditions = const [],
    this.missingDocuments = const [],
    this.missingInformation = const [],
    this.officialLink,
    this.applyLink,
    this.applicationProcess,
    this.benefits,
    this.eligibility,
    this.documentsRequired,
    this.applyLinks = const [],
    this.applicationStatus = 'open',
    this.isApplicationOpen = true,
    this.explanation,
  });

  String get summary => isOfficialListing && description.trim().isEmpty
      ? 'Check the official source for eligibility details.'
      : description;

  /// Factory constructor to parse from Backend API JSON response or raw Mongo Scheme doc
  factory SchemeItem.fromJson(Map<String, dynamic> json) {
    // 1. Check if wrapped in updater worker document structure
    final Map<String, dynamic> data = (json['data'] is Map<String, dynamic>)
        ? json['data'] as Map<String, dynamic>
        : json;

    final String id = json['scheme_key']?.toString() ??
        json['id']?.toString() ??
        data['slug']?.toString() ??
        '';

    final String title = json['scheme_title']?.toString() ??
        data['title']?.toString() ??
        data['name']?.toString() ??
        json['name']?.toString() ??
        json['title']?.toString() ??
        '';

    final String description = data['description']?.toString() ??
        json['description']?.toString() ??
        '';

    final String? state = json['state']?.toString() ?? data['state']?.toString();

    // Level normalization
    final String rawLevel = data['level']?.toString() ?? json['level']?.toString() ?? '';
    final level = switch (rawLevel.trim().toLowerCase()) {
      'central' || 'central scheme' => 'Central',
      'state' || 'state scheme' => 'State',
      _ => rawLevel.trim(),
    };

    // Categories parsing
    String category = 'General';
    final dynamic rawCats = data['categories'] ?? json['categories'] ?? json['category'];
    if (rawCats is List && rawCats.isNotEmpty) {
      category = _cleanCategoryName(rawCats.first.toString());
    } else if (rawCats is String && rawCats.trim().isNotEmpty) {
      category = _cleanCategoryName(rawCats);
    }

    // Tags parsing
    List<String> tags = [];
    final dynamic rawTags = data['tags'] ?? json['tags'];
    if (rawTags is List) {
      tags = rawTags.map((e) => e.toString().trim()).where((t) => t.isNotEmpty).toList();
    } else if (rawTags is String && rawTags.trim().isNotEmpty) {
      tags = rawTags
          .split(',')
          .map((e) => e.trim())
          .where((t) => t.isNotEmpty)
          .toList();
    }
    if (category != 'General' && !tags.contains(category)) {
      tags.insert(0, category);
    }
    if (level.isNotEmpty && !tags.contains(level)) {
      tags.insert(0, level);
    }

    // Source verification alone says nothing about eligibility or applications.
    if (json['verification_scope'] == 'official_listing') {
      return SchemeItem(
        id: id,
        title: title,
        description: description,
        category: category,
        level: level,
        state: state,
        tags: tags,
        isOfficialListing: true,
        officialLink: json['source_url']?.toString(),
        matchBadge: 'Official listing',
        matchBadgeBg: const Color(0xFFEFF4FF),
        matchBadgeTextColor: const Color(0xFF243580),
        iconFallback: _categoryIcon(category),
        iconBg: _categoryBg(category),
        iconColor: _categoryIconColor(category),
        benefitAmount: '',
        applicationStatus: 'unknown',
        isApplicationOpen: false,
      );
    }

    // Benefit amount extraction
    String benefitAmount = json['benefit_amount']?.toString() ?? '';
    if (benefitAmount.isEmpty) {
      final rawBenefits = data['benefits']?.toString() ?? '';
      benefitAmount = _extractBenefitAmount(rawBenefits, '');
    }

    // Match badge & percentage
    int matchPercentage = (json['match_percentage'] as num?)?.toInt() ?? 0;
    final matchBadge = switch(json['status']) {
      'eligible' => json['is_application_open']==false ? 'Applications closed' : 'Likely eligible',
      'ineligible' => 'Conditions unmet',
      'needs_more_information' => 'More information needed',
      _ => 'Check eligibility',
    };
    final badgeBg = json['status']=='eligible' ? const Color(0xFFDCFCE7) : const Color(0xFFEFF4FF);
    final badgeTextColor = json['status']=='eligible' ? const Color(0xFF15803D) : const Color(0xFF243580);

    // Category styling & icons
    final iconFallback = _categoryIcon(category);
    final iconBg = _categoryBg(category);
    final iconColor = _categoryIconColor(category);

    // Diagnostic and recommendation lists
    List<String> passedConditions = [];
    if (json['passed_conditions'] is List && (json['passed_conditions'] as List).isNotEmpty) {
      passedConditions = (json['passed_conditions'] as List).map((e) => e.toString()).toList();
    }
    List<String> failedConditions = [];
    if (json['failed_conditions'] is List && (json['failed_conditions'] as List).isNotEmpty) {
      failedConditions = (json['failed_conditions'] as List).map((e) => e.toString()).toList();
    }
    List<String> missingDocuments = [];
    if (json['missing_documents'] is List && (json['missing_documents'] as List).isNotEmpty) {
      missingDocuments = (json['missing_documents'] as List)
          .map((e) => e.toString().replaceAll('&amp;', '&').replaceAll('&quot;', '"').replaceAll('<br>', '').trim())
          .where((e) => e.isNotEmpty && e != '<br>')
          .toList();
    }

    List<Map<String, dynamic>> missingInformation = [];
    if (json['missing_information'] is List) {
      for (final m in json['missing_information'] as List) {
        if (m is Map) {
          missingInformation.add(Map<String, dynamic>.from(m));
        }
      }
    }
    final String? officialLink = json['source_url']?.toString() ??
        data['official_link']?.toString() ??
        data['url']?.toString() ??
        json['url']?.toString();
    final String? applyLink = json['apply_link']?.toString() ??
        data['apply_link']?.toString() ??
        officialLink;
    final String? applicationProcess = json['application_process']?.toString() ??
        data['application_process']?.toString();
    final List<String> applyLinks = [];
    final dynamic rawLinks = json['apply_links'] ?? data['apply_links'];
    if (rawLinks is List) {
      applyLinks.addAll(rawLinks.map((e) => e.toString().trim()).where((e) => e.isNotEmpty));
    }
    final String applicationStatus = json['application_status']?.toString() ?? 'open';
    final bool isApplicationOpen = json['is_application_open'] ?? (applicationStatus != 'closed');
    final String? explanation = json['explanation']?.toString();

    final bool isEligible = json['status'] != null
        ? (json['status'] == 'eligible')
        : false;

    final String? benefits = json['benefits']?.toString() ?? data['benefits']?.toString();
    final String? eligibility = json['eligibility']?.toString() ?? data['eligibility']?.toString();
    final String? documentsRequired = json['documents_required']?.toString() ?? data['documents_required']?.toString();

    return SchemeItem(
      id: id,
      title: title,
      description: description,
      category: category,
      level: level,
      state: state,
      matchBadge: matchBadge,
      matchBadgeBg: badgeBg,
      matchBadgeTextColor: badgeTextColor,
      imageUrl: json['image_url']?.toString() ?? data['image_url']?.toString(),
      iconFallback: iconFallback,
      iconBg: iconBg,
      iconColor: iconColor,
      matchPercentage: matchPercentage,
      isEligible: isEligible,
      benefitAmount: benefitAmount,
      tags: tags,
      passedConditions: passedConditions,
      failedConditions: failedConditions,
      missingDocuments: missingDocuments,
      missingInformation: missingInformation,
      officialLink: officialLink,
      applyLink: applyLink,
      applicationProcess: applicationProcess,
      benefits: benefits,
      eligibility: eligibility,
      documentsRequired: documentsRequired,
      applyLinks: applyLinks,
      applicationStatus: applicationStatus,
      isApplicationOpen: isApplicationOpen,
      explanation: explanation,
    );
  }

  static String _cleanCategoryName(String raw) {
    if (raw.toLowerCase().contains('agriculture')) return 'Agriculture';
    if (raw.toLowerCase().contains('health')) return 'Health';
    if (raw.toLowerCase().contains('education')) return 'Education';
    if (raw.toLowerCase().contains('housing')) return 'Housing';
    if (raw.toLowerCase().contains('clean energy') || raw.toLowerCase().contains('solar')) return 'Clean Energy';
    if (raw.toLowerCase().contains('women')) return 'Women & Child';
    if (raw.toLowerCase().contains('skill') || raw.toLowerCase().contains('employment')) return 'Employment';
    if (raw.toLowerCase().contains('social welfare')) return 'Social Security';
    if (raw.toLowerCase().contains('business') || raw.toLowerCase().contains('entrepreneur')) return 'MSME';
    return raw.split(',').first.split('&').first.trim();
  }

  static String _extractBenefitAmount(String benefits, String desc) {
    final text = '$benefits $desc';
    final reg = RegExp(r'₹\s*[\d,]+(?:\s*(?:Lakhs?|Crores?|per year|/year|per month|/month))?', caseSensitive: false);
    final match = reg.firstMatch(text);
    if (match != null) {
      return match.group(0)!.trim();
    }
    return '';
  }

  static IconData _categoryIcon(String category) {
    switch (category) {
      case 'Agriculture':
        return Icons.eco_rounded;
      case 'Health':
        return Icons.local_hospital_rounded;
      case 'Education':
        return Icons.school_rounded;
      case 'Housing':
        return Icons.home_work_rounded;
      case 'Clean Energy':
        return Icons.wb_sunny_rounded;
      case 'Women & Child':
        return Icons.diversity_1_rounded;
      case 'Employment':
        return Icons.work_rounded;
      case 'MSME':
        return Icons.trending_up_rounded;
      case 'Social Security':
        return Icons.account_balance_rounded;
      default:
        return Icons.account_balance_rounded;
    }
  }

  static Color _categoryBg(String category) {
    switch (category) {
      case 'Agriculture':
        return const Color(0xFFD1FAE5);
      case 'Health':
        return const Color(0xFFFEE2E2);
      case 'Education':
        return const Color(0xFFE0F2FE);
      case 'Housing':
        return const Color(0xFFCFFAFE);
      case 'Clean Energy':
        return const Color(0xFFFEF3C7);
      case 'Women & Child':
        return const Color(0xFFFCE7F3);
      case 'Employment':
        return const Color(0xFFF3E8FF);
      case 'MSME':
        return const Color(0xFFE0E7FF);
      default:
        return const Color(0xFFF2F3FF);
    }
  }

  static Color _categoryIconColor(String category) {
    switch (category) {
      case 'Agriculture':
        return const Color(0xFF059669);
      case 'Health':
        return const Color(0xFFDC2626);
      case 'Education':
        return const Color(0xFF0284C7);
      case 'Housing':
        return const Color(0xFF0891B2);
      case 'Clean Energy':
        return const Color(0xFFD97706);
      case 'Women & Child':
        return const Color(0xFFDB2777);
      case 'Employment':
        return const Color(0xFF7C3AED);
      case 'MSME':
        return const Color(0xFF4338CA);
      default:
        return const Color(0xFF3525CD);
    }
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'title': title,
      'description': description,
      'category': category,
      'level': level,
      'state': state,
      'match_badge': matchBadge,
      'image_url': imageUrl,
      'match_percentage': matchPercentage,
      'is_eligible': isEligible,
      'benefit_amount': benefitAmount,
      'tags': tags,
    };
  }
}
