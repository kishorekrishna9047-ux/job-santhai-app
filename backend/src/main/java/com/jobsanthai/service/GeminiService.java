package com.jobsanthai.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobsanthai.dto.ExtractedProfileDto;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
public class GeminiService {

    private static final Logger log = LoggerFactory.getLogger(GeminiService.class);
    private static final Pattern NUMBER_PATTERN = Pattern.compile("(\\d[\\d,]*)");

    private final ObjectMapper objectMapper;
    private final RestClient restClient;
    private final String apiKey;
    private final String model;
    private final String baseUrl;

    public GeminiService(
            ObjectMapper objectMapper,
            @Value("${gemini.api.key:}") String apiKey,
            @Value("${gemini.api.model:gemini-2.5-flash}") String model,
            @Value("${gemini.api.url:https://generativelanguage.googleapis.com/v1beta/models}") String baseUrl) {
        this.objectMapper = objectMapper;
        this.restClient = RestClient.create();
        this.apiKey = apiKey == null ? "" : apiKey.trim();
        this.model = model;
        this.baseUrl = baseUrl;
    }

    public ExtractedProfileDto extractProfileKeywords(String userMessage, String currentStep) {
        if (apiKey.isEmpty()) {
            log.warn("GEMINI_API_KEY is not set. Using local fallback extractor for step {}", currentStep);
            return fallbackExtract(userMessage, currentStep);
        }

        String prompt = buildPrompt(userMessage, currentStep);
        Map<String, Object> requestBody = Map.of(
                "contents", List.of(
                        Map.of("parts", List.of(Map.of("text", prompt)))
                ),
                "generationConfig", Map.of(
                        "temperature", 0.1,
                        "responseMimeType", "application/json"
                )
        );

        try {
            String url = String.format("%s/%s:generateContent?key=%s", baseUrl, model, apiKey);
            String responseBody = restClient.post()
                    .uri(url)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(requestBody)
                    .retrieve()
                    .body(String.class);

            if (responseBody == null || responseBody.isBlank()) {
                throw new IllegalStateException("Empty response from Gemini API");
            }

            JsonNode root = objectMapper.readTree(responseBody);
            JsonNode textNode = root.path("candidates").path(0)
                    .path("content").path("parts").path(0).path("text");

            if (textNode.isMissingNode() || textNode.asText().isBlank()) {
                throw new IllegalStateException("Missing candidate text in Gemini response");
            }

            return parseAndValidateJson(textNode.asText());
        } catch (Exception ex) {
            log.error("Gemini extraction failed ({}). Falling back to local extraction.", ex.getMessage());
            return fallbackExtract(userMessage, currentStep);
        }
    }

    public ExtractedProfileDto parseAndValidateJson(String rawJson) throws JsonProcessingException {
        String cleaned = rawJson.trim();
        if (cleaned.startsWith("```")) {
            cleaned = cleaned.replaceFirst("^```(?:json)?\\s*", "")
                    .replaceFirst("\\s*```$", "")
                    .trim();
        }

        ExtractedProfileDto dto = objectMapper.readValue(cleaned, ExtractedProfileDto.class);
        if (dto.getExpectedSalary() != null && dto.getExpectedSalary() < 0) {
            throw new IllegalArgumentException("expected_salary cannot be negative");
        }
        if (dto.getShift() != null && !dto.getShift().isBlank()) {
            dto.setShift(normalizeShift(dto.getShift()));
        }
        return dto;
    }

    private String buildPrompt(String userMessage, String currentStep) {
        return """
                You are a strict JSON keyword extractor for a job-matching assistant called JobSanthai.
                The candidate may answer in English, Tamil, or Tanglish (Tamil written in English).
                Current question step: %s
                Candidate message: "%s"

                Extract any mentioned job profile fields and return STRICT JSON ONLY (no markdown, no explanation) with these exact keys:
                {
                  "role": string or null,
                  "city": string or null,
                  "skills": comma-separated string or null,
                  "experience": string or null,
                  "shift": "full-time" | "part-time" | "internship" | null,
                  "expected_salary": integer monthly salary in INR or null
                }

                Rules:
                - If the user only says a greeting or generic request like "I need a job", "looking for a job", "வேலை வேண்டும்", or "job venum" WITHOUT naming a specific job role, set "role": null.
                - If the user updates a previously mentioned field (e.g., "Actually, I prefer Chennai instead" or "change role to driver"), extract that updated field even if it does not match the current question step.
                - If the user skips an optional question (e.g., "skip", "any", "no preference", "பரவாயில்லை"), set "skills": "Any" (when on SKILLS) or "expected_salary": 0 (when on EXPECTED_SALARY).
                - Translate Tamil/Tanglish values into clean English keywords where appropriate (e.g., "திருச்சி" -> "Trichy", "சென்னை" -> "Chennai", "முழு நேரம்" -> "full-time", "பகுதி நேரம்" -> "part-time", "புதியவர்" -> "Fresher").
                - If a salary is like "15k" or "15000", output 15000.
                - Only fill fields clearly present in the message (or directly answering the current step). Use null for anything not mentioned.
                """.formatted(currentStep, userMessage.replace("\"", "\\\""));
    }

    public boolean isSkipIntent(String message) {
        if (message == null) return false;
        String lower = message.trim().toLowerCase();
        return lower.equals("skip")
                || lower.equals("skip pannu")
                || lower.equals("anything")
                || lower.equals("any")
                || lower.equals("no preference")
                || lower.equals("none")
                || lower.equals("dont know")
                || lower.equals("don't know")
                || lower.contains("பரவாயில்லை")
                || lower.contains("தெரியாது");
    }

    private ExtractedProfileDto fallbackExtract(String message, String currentStep) {
        ExtractedProfileDto dto = new ExtractedProfileDto();
        String trimmed = message == null ? "" : message.trim();
        if (trimmed.isEmpty()) return dto;

        String step = currentStep == null ? "" : currentStep.toUpperCase();

        if (isSkipIntent(trimmed)) {
            if ("SKILLS".equals(step)) dto.setSkills("Any");
            if ("EXPECTED_SALARY".equals(step)) dto.setExpectedSalary(0);
            return dto;
        }

        // Cross-step / explicit update detection so users can change city, shift, role, etc. at any time
        String detectedCity = detectCity(trimmed);
        if (detectedCity != null && (!"ROLE".equals(step) || isUpdatePhrase(trimmed))) {
            dto.setCity(detectedCity);
        }

        String detectedShift = detectShift(trimmed);
        if (detectedShift != null && (!"ROLE".equals(step) || isUpdatePhrase(trimmed))) {
            dto.setShift(detectedShift);
        }

        String detectedExp = detectExperience(trimmed);
        if (detectedExp != null && (!"ROLE".equals(step) || isUpdatePhrase(trimmed))) {
            dto.setExperience(detectedExp);
        }

        if (isRoleChangePhrase(trimmed)) {
            String updatedRole = cleanRolePhrase(trimmed);
            if (updatedRole != null) {
                dto.setRole(updatedRole);
            }
        }

        switch (step) {
            case "ROLE" -> {
                if (!isGenericJobRequest(trimmed)) {
                    String role = cleanRolePhrase(trimmed);
                    if (role != null) {
                        dto.setRole(role);
                    }
                }
            }
            case "CITY" -> {
                if (dto.getCity() == null) {
                    dto.setCity(normalizeCity(trimmed));
                }
            }
            case "SKILLS" -> {
                if (dto.getCity() == null && dto.getShift() == null && dto.getRole() == null) {
                    dto.setSkills(trimmed);
                }
            }
            case "EXPERIENCE" -> {
                if (dto.getExperience() == null) {
                    dto.setExperience(normalizeExperience(trimmed));
                }
            }
            case "SHIFT" -> {
                if (dto.getShift() == null) {
                    dto.setShift(normalizeShift(trimmed));
                }
            }
            case "EXPECTED_SALARY" -> dto.setExpectedSalary(parseSalary(trimmed));
            default -> {
                // COMPLETED or non-profile steps: cross-step updates already extracted above
            }
        }
        return dto;
    }

    private boolean isGenericJobRequest(String input) {
        String lower = input.toLowerCase()
                .replaceAll("[.!?,]", " ")
                .replaceAll("\\s+", " ")
                .trim();
        return lower.equals("hi")
                || lower.equals("hello")
                || lower.equals("hey")
                || lower.equals("vanakkam")
                || lower.equals("வணக்கம்")
                || lower.equals("i need a job")
                || lower.equals("need a job")
                || lower.equals("i want a job")
                || lower.equals("want a job")
                || lower.equals("looking for a job")
                || lower.equals("looking for job")
                || lower.equals("job")
                || lower.equals("jobs")
                || lower.equals("job please")
                || lower.equals("find me a job")
                || lower.equals("job venum")
                || lower.equals("velai venum")
                || lower.equals("enaku velai venum")
                || lower.equals("enakku velai venum")
                || lower.contains("வேலை வேண்டும்")
                || lower.contains("வேலை தேடுகிறேன்");
    }

    private boolean isUpdatePhrase(String input) {
        String lower = input.toLowerCase();
        return lower.contains("instead")
                || lower.contains("actually")
                || lower.contains("change")
                || lower.contains("prefer")
                || lower.contains("update")
                || lower.contains("maathu")
                || lower.contains("மாற்று");
    }

    private boolean isRoleChangePhrase(String input) {
        String lower = input.toLowerCase();
        return (lower.contains("change role")
                || lower.contains("role to")
                || lower.contains("instead")
                || lower.contains("actually"))
                && (lower.contains("job") || lower.contains("role") || lower.contains("developer")
                || lower.contains("driver") || lower.contains("intern") || lower.contains("tester")
                || lower.contains("designer") || lower.contains("accountant") || lower.contains("sales"));
    }

    private String cleanRolePhrase(String input) {
        String cleaned = input
                .replaceAll("(?i)\\b(actually|i prefer|i want|i need|looking for|change role to|role to|instead|a|an|the|job|jobs|role|position|please|venum|வேலை|வேண்டும்)\\b", " ")
                .replaceAll("[.!?,]", " ")
                .replaceAll("\\s+", " ")
                .trim();
        return cleaned.isEmpty() ? null : cleaned;
    }

    private String detectCity(String input) {
        String lower = input.toLowerCase();
        if (lower.contains("திருச்சி") || lower.contains("trichy") || lower.contains("tiruchirappalli")) return "Trichy";
        if (lower.contains("தஞ்சாவூர்") || lower.contains("thanjavur")) return "Thanjavur";
        if (lower.contains("கரூர்") || lower.contains("karur")) return "Karur";
        if (lower.contains("புதுக்கோட்டை") || lower.contains("pudukkottai")) return "Pudukkottai";
        if (lower.contains("மதுரை") || lower.contains("madurai")) return "Madurai";
        if (lower.contains("சென்னை") || lower.contains("chennai")) return "Chennai";
        if (lower.contains("கோயம்புத்தூர்") || lower.contains("coimbatore")) return "Coimbatore";
        if (lower.contains("சேலம்") || lower.contains("salem")) return "Salem";
        if (lower.contains("ஈரோடு") || lower.contains("erode")) return "Erode";
        if (lower.contains("திருநெல்வேலி") || lower.contains("tirunelveli")) return "Tirunelveli";
        return null;
    }

    private String normalizeCity(String input) {
        String detected = detectCity(input);
        if (detected != null) return detected;
        String cleaned = input
                .replaceAll("(?i)\\b(actually|i prefer|in|at|location|city|instead|venum)\\b", " ")
                .replaceAll("[.!?,]", " ")
                .replaceAll("\\s+", " ")
                .trim();
        return cleaned.isEmpty() ? input.trim() : cleaned;
    }

    private String detectShift(String input) {
        String lower = input.toLowerCase();
        if (lower.contains("part-time") || lower.contains("part time") || lower.contains("பகுதி")) {
            return "part-time";
        }
        if (lower.contains("intern") || lower.contains("பயிற்சி")) {
            return "internship";
        }
        if (lower.contains("full-time") || lower.contains("full time") || lower.contains("முழு")) {
            return "full-time";
        }
        return null;
    }

    private String normalizeShift(String input) {
        String detected = detectShift(input);
        return detected != null ? detected : input.trim();
    }

    private String detectExperience(String input) {
        String lower = input.toLowerCase();
        if (lower.contains("fresher") || lower.contains("no experience") || lower.contains("புதியவர்") || lower.contains("அனுபவம் இல்லை")) {
            return "Fresher";
        }
        if (lower.matches(".*\\d+\\s*(year|years|yr|yrs|ஆண்டு|வருடம்).*")) {
            return input.trim();
        }
        return null;
    }

    private String normalizeExperience(String input) {
        String detected = detectExperience(input);
        return detected != null ? detected : input.trim();
    }

    private Integer parseSalary(String input) {
        String lower = input.toLowerCase().replaceAll("\\s+", "");
        Matcher m = NUMBER_PATTERN.matcher(lower);
        if (!m.find()) return null;
        int value = Integer.parseInt(m.group(1).replace(",", ""));
        if (lower.contains("k") && value < 1000) {
            value *= 1000;
        }
        return value;
    }
}
