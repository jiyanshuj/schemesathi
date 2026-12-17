import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../citizen_form/app_preferences.dart';
import '../citizen_form/form_service.dart';

typedef Json = Map<String, dynamic>;

String label(String key) {
  const text = {
    'home': ['Home', 'होम', 'मुख्यपृष्ठ', 'হোম', 'મુખ્ય પૃષ્ઠ', 'முகப்பு'],
    'schemes': [
      'Schemes',
      'योजनाएँ',
      'योजना',
      'প্রকল্প',
      'યોજનાઓ',
      'திட்டங்கள்',
    ],
    'alerts': [
      'Notifications',
      'सूचनाएँ',
      'सूचना',
      'বিজ্ঞপ্তি',
      'સૂચનાઓ',
      'அறிவிப்புகள்',
    ],
    'profile': [
      'Profile',
      'प्रोफ़ाइल',
      'प्रोफाइल',
      'প্রোফাইল',
      'પ્રોફાઇલ',
      'சுயவிவரம்',
    ],
    'next': [
      'Proceed to Next Step',
      'आगे बढ़ें',
      'पुढे जा',
      'এগিয়ে যান',
      'આગળ વધો',
      'அடுத்து',
    ],
    'submit': [
      'Save and see matches',
      'सहेजें और योजनाएँ देखें',
      'जतन करा व योजना पहा',
      'সংরক্ষণ করে প্রকল্প দেখুন',
      'સાચવો અને યોજનાઓ જુઓ',
      'சேமித்து திட்டங்களைப் பார்க்கவும்',
    ],
    'draft': [
      'Save draft',
      'ड्राफ्ट सहेजें',
      'मसुदा जतन करा',
      'খসড়া সংরক্ষণ',
      'ડ્રાફ્ટ સાચવો',
      'வரைவைச் சேமி',
    ],
    'recheck': [
      'Recheck answers',
      'फिर जाँचें',
      'पुन्हा तपासा',
      'আবার যাচাই করুন',
      'ફરી તપાસો',
      'மீண்டும் சரிபார்',
    ],
    'review': [
      'Review your answers',
      'अपने उत्तर जाँचें',
      'उत्तरे तपासा',
      'উত্তর পর্যালোচনা',
      'જવાબો તપાસો',
      'பதில்களைச் சரிபார்',
    ],
    'self': [
      'Self-reported readiness only.',
      'यह आपकी दी हुई जानकारी है।',
      'ही तुम्ही दिलेली माहिती आहे.',
      'এটি আপনার দেওয়া তথ্য।',
      'આ માહિતી તમે આપી છે.',
      'இது நீங்கள் அளித்த தகவல்.',
    ],
    'why_yes': [
      'All required checks passed.',
      'सभी आवश्यक शर्तें पूरी हुईं।',
      'सर्व आवश्यक अटी पूर्ण झाल्या.',
      'সমস্ত প্রয়োজনীয় শর্ত পূরণ হয়েছে।',
      'બધી જરૂરી શરતો પૂરી થઈ.',
      'அனைத்து தேவைகளும் பூர்த்தியாகின.',
    ],
    'why_no': [
      'A mandatory condition is unmet.',
      'एक आवश्यक शर्त पूरी नहीं हुई।',
      'एक अट पूर्ण झाली नाही.',
      'একটি শর্ত পূরণ হয়নি।',
      'એક જરૂરી શરત પૂરી થઈ નથી.',
      'ஒரு நிபந்தனை பூர்த்தியாகவில்லை.',
    ],
    'why_more': [
      'Some answers are missing.',
      'कुछ उत्तर बाकी हैं।',
      'काही उत्तरे बाकी आहेत.',
      'কিছু উত্তর বাকি।',
      'કેટલાક જવાબો બાકી છે.',
      'சில பதில்கள் தேவை.',
    ],

    'eligible': [
      'Likely eligible',
      'संभावित पात्र',
      'संभाव्य पात्र',
      'সম্ভবত যোগ্য',
      'સંભવિત પાત્ર',
      'தகுதி இருக்கலாம்',
    ],
    'ineligible': [
      'Conditions unmet',
      'शर्तें पूरी नहीं हुईं',
      'अटी पूर्ण नाहीत',
      'শর্ত পূরণ হয়নি',
      'શરતો પૂરી નથી',
      'நிபந்தனைகள் பூர்த்தியாகவில்லை',
    ],
    'needs_more_information': [
      'More information needed',
      'अधिक जानकारी चाहिए',
      'अधिक माहिती आवश्यक',
      'আরও তথ্য দরকার',
      'વધુ માહિતી જોઈએ',
      'மேலும் தகவல் தேவை',
    ],
    'documents': [
      'My documents',
      'मेरे दस्तावेज़',
      'माझी कागदपत्रे',
      'আমার নথি',
      'મારા દસ્તાવેજો',
      'என் ஆவணங்கள்',
    ],
    'guidance': [
      'Guidance only. The issuing authority decides.',
      'केवल मार्गदर्शन। अंतिम निर्णय संबंधित विभाग का है।',
      'केवळ मार्गदर्शन. अंतिम निर्णय विभागाचा आहे.',
      'শুধু নির্দেশনা। কর্তৃপক্ষ সিদ্ধান্ত নেবে।',
      'માત્ર માર્ગદર્શન. અંતિમ નિર્ણય વિભાગનો છે.',
      'வழிகாட்டல் மட்டுமே. துறை முடிவு செய்யும்.',
    ],
    'saved': [
      'Saved schemes',
      'सहेजी गई योजनाएँ',
      'जतन केलेल्या योजना',
      'সংরক্ষিত প্রকল্প',
      'સાચવેલી યોજનાઓ',
      'சேமித்த திட்டங்கள்',
    ],
    'check': [
      'My eligibility',
      'मेरी पात्रता',
      'माझी पात्रता',
      'আমার যোগ্যতা',
      'મારી પાત્રતા',
      'என் தகுதி',
    ],
    'source': [
      'Official evidence',
      'आधिकारिक स्रोत',
      'अधिकृत स्रोत',
      'সরকারি উৎস',
      'સત્તાવાર સ્ત્રોત',
      'அதிகாரப்பூர்வ ஆதாரம்',
    ],
    'uncertain': [
      'Reviewed evidence unavailable',
      'समीक्षित प्रमाण उपलब्ध नहीं है',
      'पुरावा उपलब्ध नाही',
      'প্রমাণ পাওয়া যায়নি',
      'પુરાવા ઉપલબ્ધ નથી',
      'ஆதாரம் இல்லை',
    ],
    'reminders': [
      'Reminders',
      'अनुस्मारक',
      'स्मरणपत्रे',
      'অনুস্মারক',
      'રિમાઇન્ડર',
      'நினைவூட்டல்கள்',
    ],
  };
  final i = AppPreferences.supportedLanguages.indexOf(
    AppPreferences.instance.currentLanguage,
  );
  return text[key]?[i < 0 ? 0 : i] ?? key;
}

Future<void> openGuide(
  BuildContext context,
  String section, {
  String? key,
}) async {
  await Navigator.push(
    context,
    MaterialPageRoute(
      builder: (_) => Guide(section: section, schemeKey: key),
    ),
  );
}

class Guide extends StatefulWidget {
  final String section;
  final String? schemeKey;
  const Guide({super.key, required this.section, this.schemeKey});
  @override
  State<Guide> createState() => _GuideState();
}

class _GuideState extends State<Guide> {
  Json profile = {}, data = {}, details = {}, reply = {};
  final Json answers = {};
  bool busy = true, failed = false, asking = false;
  bool get officialListing =>
      details['verification_scope'] == 'official_listing';
  String get section => widget.section;
  String get id => widget.schemeKey ?? '';
  String get route => '/schemes/${Uri.encodeComponent(id)}';
  List<String> get saved => List<String>.from(profile['saved_schemes'] ?? []);
  Map<String, dynamic> get statuses =>
      Map<String, dynamic>.from(profile['recorded_status'] ?? {});

  String get answerPrefix => '$id:${data['rule_version']}:';

  Iterable<String> get storedFollowUps =>
      Map<String, dynamic>.from(profile['scheme_answers'] ?? {}).keys
          .where((key) => key.startsWith(answerPrefix));

  Json get followUps {
    final saved = Map<String, dynamic>.from(profile['scheme_answers'] ?? {});
    final result = <String, dynamic>{};
    for (final rule in data['criteria'] ?? []) {
      final key = '$answerPrefix${rule['rule_id']}';
      final value = answers[rule['rule_id']];
      if (rule['can_save_answer'] == true &&
          value != null &&
          saved[key] != value) {
        result[key] = value;
      }
    }
    return result;
  }

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    setState(() {
      busy = true;
      failed = false;
    });
    try {
      profile = await FormService.request('/profile');
      if (id.isNotEmpty) {
        reply = {};
        details = await FormService.request(route);
        data = officialListing
            ? {}
            : await FormService.request(
                '/eligibility/check',
                post: {'scheme_key': id, 'answers': answers},
              );
      } else if (section == 'documents') {
        data = await FormService.request('/documents/checklist');
      } else if (section == 'check') {
        data = await FormService.request(
          '/eligibility/recommendations',
          post: {},
        );
      } else if (section == 'saved') {
        data = {
          'schemes': await Future.wait(
            saved.map((k) async {
              try {
                return await FormService.request(
                  '/schemes/${Uri.encodeComponent(k)}',
                );
              } catch (_) {
                return <String, dynamic>{
                  'scheme_key': k,
                  'name': 'Unavailable scheme',
                };
              }
            }),
          ),
        };
      } else if (section == 'reminders') {
        data = await FormService.request('/upcoming-milestones');
      }
    } catch (_) {
      failed = true;
    }
    if (mounted) setState(() => busy = false);
  }

  Future<void> save(Json changes) async {
    setState(() => busy = true);
    final result = await FormService.instance.updateProfile(changes);
    if (!mounted) return;
    if (result == null) {
      setState(() => busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Changes could not be saved.')),
      );
    } else {
      await load();
    }
  }

  Widget heading(String title) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 12),
    child: Text(
      title,
      style: Theme.of(context).textTheme.titleMedium
          ?.copyWith(fontWeight: FontWeight.bold),
    ),
  );
  Widget link(String title, dynamic url) => TextButton.icon(
    icon: const Icon(Icons.open_in_new),
    label: Text(title),
    onPressed: () async {
      final uri = Uri.tryParse(url.toString());
      if (uri != null &&
          uri.scheme == 'https' &&
          (uri.host.endsWith('.gov.in') || uri.host.endsWith('.nic.in'))) {
        if (await launchUrl(uri, mode: LaunchMode.externalApplication)) return;
      }
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Link unavailable')));
      }
    },
  );

  Widget schemeTile(dynamic item) => ListTile(
    contentPadding: EdgeInsets.zero,
    title: Text(item['scheme_title'] ?? item['name'] ?? item['scheme_key']),
    subtitle: Text(
      statuses[item['scheme_key']] ??
          (item['verification_scope'] == 'official_listing'
              ? 'Official listing'
              : item['explanation'] ?? ''),
    ),
    trailing: const Icon(Icons.chevron_right),
    onTap: () async {
      await openGuide(context, 'check', key: item['scheme_key']);
      if (mounted) load();
    },
  );

  Future<void> ask(String input) async {
    if (asking || input.trim().length < 2) return;
    setState(() {
      asking = true;
      reply = {};
    });
    try {
      reply = await FormService.request(
        '$route/ask',
        post: {'question': input.trim()},
      );
    } catch (_) {
      reply = {'mode': 'unavailable'};
    }
    if (mounted) setState(() => asking = false);
  }

  List<Widget> detail() {
    final info = details['data'] as Map;
    final supported = (data['citations'] as List?)?.isNotEmpty ?? false;
    final summary = info['description']?.toString().trim() ?? '';
    final sourcePage = details['source_page'];
    final quote = details['source_quote']?.toString().trim() ?? '';
    final verified = DateTime.tryParse(
      details['verified_at']?.toString() ?? '',
    );
    return [
      heading(data['scheme_title'] ?? details['name'] ?? info['title'] ?? id),
      Text(
        [
          details['authority'],
          details['state'],
          details['application_status'],
          details['deadline'],
        ].whereType<String>().join(' · '),
      ),
      Wrap(
        children: [
          TextButton.icon(
            icon: Icon(
              saved.contains(id) ? Icons.bookmark : Icons.bookmark_outline,
            ),
            label: Text(saved.contains(id) ? 'Remove bookmark' : 'Save scheme'),
            onPressed: () => save({
              'saved_schemes': saved.contains(id)
                  ? (saved..remove(id))
                  : [...saved, id],
            }),
          ),
          PopupMenuButton<String>(
            onSelected: (v) => save({
              'recorded_status': {...statuses, id: v},
              'saved_schemes': {...saved, id}.toList(),
            }),
            itemBuilder: (_) => [
              for (final v in [
                'Interested',
                'Preparing',
                'Applied',
                'Completed',
              ])
                PopupMenuItem(value: v, child: Text(v)),
            ],
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Text('My record · ${statuses[id] ?? "Set status"} ▾'),
            ),
          ),
        ],
      ),
      if (officialListing) ...[
        heading('Official listing'),
        if (verified != null)
          Text(
            'Listing checked on ${verified.toIso8601String().split('T').first}',
          ),
        if (quote.isNotEmpty) SelectableText('“$quote”'),
        if (sourcePage is int) Text('PDF page $sourcePage'),
        if (summary.isNotEmpty) ...[Text(summary), const SizedBox(height: 12)],
        const Text(
          'The scheme name appears in an official source. Eligibility rules and application dates have not been reviewed. Check the source for current details.',
        ),
        link(
          'View official source',
          sourcePage is int
              ? '${details['source_url']}#page=$sourcePage'
              : details['source_url'],
        ),
      ] else ...[
        heading(label(data['status'])),
        Text(label('guidance')),
      ],
      if (!officialListing && !supported) Text(label('uncertain')),
      if (!officialListing && supported) ...[
        Text(
          label(switch (data['status']) {
            'eligible' => 'why_yes',
            'ineligible' => 'why_no',
            _ => 'why_more',
          }),
        ),
        if (data['is_application_open'] == false)
          const Text('Applications are not currently open.'),
        for (final reason in [
          ...data['passed_conditions'],
          ...data['failed_conditions'],
        ])
          Text(reason),
        for (final rule in data['criteria'])
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(rule['description']),
            subtitle: Text(
              '${label(rule["status"])} · [${rule["references"].join(", ")}]',
            ),
          ),
        for (final q in data['missing_information']) ...[
          Text(q['question']),
          TextFormField(
            key: ValueKey(q['rule_id']),
            initialValue: answers[q['rule_id']]?.toString(),
            decoration: const InputDecoration(
              helperText: 'Optional · recheck this scheme only',
            ),
            onChanged: (v) {
              final value = v.trim();
              setState(() {
                for (final field in [q['rule_id'], q['field_name']]) {
                  if (value.isEmpty) {
                    answers.remove(field);
                  } else {
                    answers[field] = value;
                  }
                }
              });
            },
          ),
        ],
        if ((data['missing_information'] as List).isNotEmpty)
          FilledButton(onPressed: load, child: Text(label('recheck'))),
        if (followUps.isNotEmpty)
          OutlinedButton(
            onPressed: () => save({'scheme_answers': followUps}),
            child: const Text('Save answers for recommendations'),
          ),
        if (storedFollowUps.isNotEmpty)
          TextButton(
            onPressed: () {
              answers.clear();
              save({
                'scheme_answers': {for (final k in storedFollowUps) k: null},
              });
            },
            child: const Text('Clear saved answers for this scheme'),
          ),
        for (final pair in {
          'description': 'About',
          'benefits': 'Benefits',
          'eligibility': 'Published criteria',
          'exclusions': 'Exceptions',
          'application_process': 'Application guidance',
        }.entries)
          if ((info[pair.key] ?? '').toString().trim().isNotEmpty) ...[
            heading(pair.value),
            Text(info[pair.key].toString()),
          ],
        heading(label('documents')),
        Text(label('self')),
        for (final doc in data['checklist']) document(doc),
        if ((data['checklist'] as List).isEmpty)
          const Text('No reviewed requirements available.'),
        heading(label('source')),
        for (final (i, c) in (data['citations'] as List).indexed) ...[
          link(
            '[${i + 1}] ${c["title"]} · ${c["section"]} ${c["page"] ?? ""}',
            c['url'],
          ),
          SelectableText(c['quote']),
          Text(
            '${c["authority"]} · ${c["reference"]} · Retrieved ${c["retrieved_at"].toString().split("T").first}',
          ),
        ],
        if (data['is_application_open'] == true)
          for (final url in details['apply_links'])
            link('Official portal', url),
        heading('Ask about these sources'),
        TextField(
          maxLength: 300,
          textInputAction: TextInputAction.search,
          onSubmitted: ask,
          decoration: const InputDecoration(
            hintText: 'Ask a question and press Enter',
            helperText: 'Do not include personal information.',
          ),
        ),
        if (asking) const LinearProgressIndicator(),
        if (reply.isNotEmpty) ...[
          if (reply['highlight'] != null)
            Text('Local model excerpt · ${reply["highlight"]}'),
          SelectableText(reply['answer'] ?? label('uncertain')),
          if (reply['citation'] != null)
            link(reply['citation']['section'], reply['citation']['url']),
        ],
      ],
    ];
  }

  Widget document(dynamic doc) {
    final name = doc['name'] as String;
    final have = List<String>.from(profile['documents'] ?? []);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CheckboxListTile(
          title: Text(name),
          value: have.contains(name),
          subtitle: Text(
            [
              if (doc['required_at_application'] == true)
                'Needed at application',
              if (doc['description'] != name) doc['description'],
              for (final s in doc['schemes'] ?? []) s['name'],
            ].whereType<String>().join(' · '),
          ),
          onChanged: (v) => save({
            'documents': v == true ? [...have, name] : (have..remove(name)),
          }),
        ),
        if (doc['guidance_url'] != null)
          link('How to obtain it', doc['guidance_url']),
      ],
    );
  }

  List<Widget> content() {
    if (id.isNotEmpty) return detail();
    if (section == 'documents') {
      return [
        const Text('Self-reported only. Select the documents you have.'),
        if (data['documents'].isEmpty)
          const Text('No reviewed requirements for this profile yet.'),
        for (final doc in data['documents']) document(doc),
      ];
    }
    if (section == 'saved') {
      return [
        if (saved.isEmpty)
          const Text('Save a scheme from its details to see it here.'),
        for (final item in data['schemes'])
          Row(
            children: [
              Expanded(child: schemeTile(item)),
              IconButton(
                tooltip: 'Remove bookmark',
                icon: const Icon(Icons.bookmark_remove),
                onPressed: () =>
                    save({'saved_schemes': saved..remove(item['scheme_key'])}),
              ),
            ],
          ),
      ];
    }
    if (section == 'reminders') {
      final dates = Map<String, dynamic>.from(profile['reminder_dates'] ?? {});
      return [
        SwitchListTile(
          title: const Text('Show personal reminders and scheme updates'),
          value: profile['reminders_enabled'] == true,
          onChanged: (v) => save({'reminders_enabled': v}),
        ),
        if (profile['reminders_enabled'] == true) ...[
          TextField(
            decoration: const InputDecoration(
              labelText: 'Reminder title',
              helperText: 'Press Enter to choose a date',
            ),
            onSubmitted: (title) async {
              if (title.trim().isEmpty) return;
              final day = await showDatePicker(
                context: context,
                firstDate: DateTime.now(),
                lastDate: DateTime(2100),
              );
              if (day != null && mounted) {
                save({
                  'reminder_dates': {
                    ...dates,
                    title.trim(): day.toIso8601String().split('T').first,
                  },
                });
              }
            },
          ),
          for (final event in data['milestones'])
            ListTile(
              title: Text(event['title']),
              subtitle: Text(event['subtitle']),
              trailing: event['date'] != null
                  ? IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: () => save({
                        'reminder_dates': dates..remove(event['title']),
                      }),
                    )
                  : null,
              onTap: event['scheme_slug'] == null
                  ? null
                  : () =>
                        openGuide(context, 'check', key: event['scheme_slug']),
            ),
        ],
      ];
    }
    return [
      Text(label('guidance')),
      if (data['summary']['total_evaluated'] == 0)
        const Text(
          'No schemes with reviewed eligibility rules are available yet.',
        ),
      for (final key in [
        'eligible',
        'needs_more_information',
        'ineligible',
        'application_closed',
      ])
        if (data[key].isNotEmpty) ...[
          heading(
            key == 'application_closed' ? 'Applications closed' : label(key),
          ),
          for (final row in data[key]) schemeTile(row),
        ],
    ];
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(officialListing ? 'Scheme details' : label(section)),
    ),
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: busy
              ? const Center(child: CircularProgressIndicator())
              : failed
              ? Center(
                  child: OutlinedButton(
                    onPressed: load,
                    child: const Text('Unavailable. Retry'),
                  ),
                )
              : ListView(
                  padding: const EdgeInsets.all(20),
                  children: content(),
                ),
        ),
      ),
    ),
  );
}
