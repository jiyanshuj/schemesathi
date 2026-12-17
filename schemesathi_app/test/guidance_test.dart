import 'package:flutter_application_1/citizen_form/form.dart';

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter_application_1/citizen_form/form_service.dart';
import 'package:flutter_application_1/schemes/guidance.dart';
import 'package:flutter_application_1/schemes/scheme_model.dart';
import 'package:flutter_application_1/schemes/scheme_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    await FormService.clearSession();
  });

  test('empty catalogue stays empty', () async {
    final items = await http.runWithClient(
      () => SchemeService.instance.fetchSchemes(),
      () => MockClient((_) async => http.Response('{"schemes":[]}', 200)),
    );
    expect(items, isEmpty);
  });

  test('catalogue text cannot create matches or a document verdict', () {
    final scheme = SchemeItem.fromJson({
      'scheme_key': 'fixture',
      'data': {
        'title': 'Sample',
        'eligibility': 'Example',
        'documents_required': 'Example',
      },
    });
    expect(scheme.matchPercentage, 0);
    expect(scheme.isEligible, false);
    expect(scheme.passedConditions, isEmpty);
    expect(scheme.missingDocuments, isEmpty);
    expect(scheme.benefitAmount, isEmpty);
  });

  test(
    'guest session persists and profile queries contain no identity',
    () async {
      final tokens = <String>[];
      await http.runWithClient(
        () async {
          await FormService.instance.fetchFullProfile(
            email: 'fixture@example.org',
          );
          await FormService.instance.updateProfile({
            'documents': ['Test'],
          });
        },
        () => MockClient((request) async {
          expect(request.url.query, isEmpty);
          tokens.add(request.headers['X-Guest-Token']!);
          return http.Response('{}', 200);
        }),
      );
      expect(tokens.length, 2);
      expect(tokens.toSet().length, 1);
      expect(tokens.first.length, 64);
    },
  );

  testWidgets('save follow-ups only for this scheme and rule version', (
    tester,
  ) async {
    final saved = <String, dynamic>{};
    await http.runWithClient(
      () async {
        await tester.pumpWidget(
          const MaterialApp(
            home: Guide(section: 'check', schemeKey: 'item'),
          ),
        );
        await tester.pumpAndSettle();
        final question = find.byType(TextFormField);
        await tester.ensureVisible(question);
        await tester.enterText(question, 'yes');
        await tester.pumpAndSettle();
        final save = find.text('Save answers for recommendations');
        await tester.ensureVisible(save);
        await tester.tap(save);
        await tester.pumpAndSettle();
        expect(saved, {'item:4:condition': 'yes'});
        final clear = find.text('Clear saved answers for this scheme');
        await tester.ensureVisible(clear);
        await tester.tap(clear);
        await tester.pumpAndSettle();
        expect(saved, {'item:4:condition': null});
      },
      () => MockClient((request) async {
        if (request.method == 'PUT') {
          saved.addAll(jsonDecode(request.body)['scheme_answers']);
        }
        final response = switch (request.url.path) {
          '/profile' => {'scheme_answers': saved},
          '/schemes/item' => {'data': {}, 'apply_links': []},
          '/eligibility/check' => {
            'status': 'needs_more_information',
            'rule_version': 4,
            'citations': [
              {
                'title': 'Sample',
                'url': 'https://example.gov.in/',
                'quote': 'Sample quote',
              },
            ],
            'criteria': [
              {
                'rule_id': 'condition',
                'description': 'Condition',
                'status': 'needs_more_information',
                'references': [1],
                'can_save_answer': true,
              },
            ],
            'failed_conditions': [],
            'passed_conditions': [],
            'checklist': [],
            'missing_information': [
              {
                'question': 'Confirm?',
                'rule_id': 'condition',
                'field_name': 'other',
              },
            ],
          },
          _ => <String, dynamic>{},
        };
        return http.Response(jsonEncode(response), 200);
      }),
    );
  });

  testWidgets('readiness toggle persists the selected document', (
    tester,
  ) async {
    var checked = false;
    await http.runWithClient(
      () async {
        await tester.pumpWidget(
          const MaterialApp(home: Guide(section: 'documents')),
        );
        await tester.pumpAndSettle(
          const Duration(milliseconds: 100),
          EnginePhase.sendSemanticsUpdate,
          const Duration(seconds: 3),
        );
        expect(find.text('Land record fixture'), findsOneWidget);
        await tester.tap(find.byType(Checkbox));
        await tester.pumpAndSettle(
          const Duration(milliseconds: 100),
          EnginePhase.sendSemanticsUpdate,
          const Duration(seconds: 3),
        );
        expect(checked, isTrue);
        expect(tester.widget<Checkbox>(find.byType(Checkbox)).value, isTrue);
      },
      () => MockClient((request) async {
        if (request.method == 'PUT') {
          checked = jsonDecode(
            request.body,
          )['documents'].contains('Land record fixture');
        }
        return http.Response(
          jsonEncode({
            'documents': request.url.path == '/documents/checklist'
                ? [
                    {'name': 'Land record fixture'},
                  ]
                : [if (checked) 'Land record fixture'],
          }),
          200,
        );
      }),
    );
  });

  testWidgets(
    'guest can save a draft, skip sensitive answers, review and submit',
    (tester) async {
      var submitted = false;
      var drafted = false;
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            MaterialApp(
              home: const CitizenProfileSetupPage(),
              routes: {
                '/home': (_) => const Scaffold(body: Text('Saved profile')),
              },
            ),
          );
          await tester.pumpAndSettle();
          expect(find.text('Preferred name (optional)'), findsOneWidget);
          await tester.tap(find.text('Save draft'));
          await tester.pumpAndSettle();
          expect(drafted, isTrue);
          for (int i = 0; i < 4; i++) {
            await tester.tap(find.text('Proceed to Next Step'));
            await tester.pumpAndSettle();
          }
          expect(find.text('Review your answers'), findsOneWidget);
          await tester.tap(find.text('Save and see matches'));
          await tester.pumpAndSettle();
          expect(submitted, isTrue);
          expect(find.text('Saved profile'), findsOneWidget);
        },
        () => MockClient((req) async {
          if (req.url.path == '/profiles/me' && req.method == 'PUT') {
            drafted = jsonDecode(req.body)['draft'] != null;
          }
          if (req.url.path == '/submit') {
            final data = jsonDecode(req.body);
            expect(data['documents'], isEmpty);
            expect(data['social_category'], isEmpty);
            expect(data['gender'], isEmpty);
            expect(data['annual_income'], isEmpty);
            expect(data.containsKey('family_id'), isFalse);
            submitted = true;
          }
          return http.Response('{"documents":[]}', 200);
        }),
      );
    },
  );
}
